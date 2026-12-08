import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart';
import 'package:uuid/uuid.dart';

import '../../../core/database/app_database.dart';
import '../../../core/database/library_location.dart';
import 'backup_service.dart';

/// 已校验通过的备份内容。
class BackupBundle {
  const BackupBundle({
    required this.sourcePath,
    required this.manifest,
    required this.databaseBytes,
    required this.attachments,
  });

  final String sourcePath;
  final BackupManifest manifest;
  final List<int> databaseBytes;

  /// 相对路径（attachments/xxx）→ 文件字节。
  final Map<String, List<int>> attachments;
}

/// 恢复结果统计。
class RestoreMergeResult {
  const RestoreMergeResult({
    required this.messages,
    required this.topics,
    required this.attachments,
  });

  final int messages;
  final int topics;
  final int attachments;
}

/// 备份恢复服务。
///
/// 恢复分两种模式：
/// - 覆盖：目标库非空时用户明确选择，整库替换；
/// - 合并：按 message_id 去重，备份优先；分类按名称复用，附件按 ID 去重。
///
/// 两种模式都必须“先校验、后写入”，任何一步失败都不能破坏现有资料库。
class RestoreService {
  const RestoreService();

  static const int supportedFormatVersion = 1;
  static const _uuid = Uuid();

  /// 读取并校验备份文件。
  ///
  /// 校验项：
  /// - ZIP 能否解开；
  /// - manifest.json 是否存在、格式版本是否支持；
  /// - 备份 schema 是否比当前 App 还新（新版本结构无法降级）；
  /// - library.db 是否存在；
  /// - manifest 里列出的每个文件 SHA-256 是否一致；
  /// - 附件路径不能包含 ..，防止解压到资料库之外。
  Future<BackupBundle> inspect(String sourcePath) async {
    final file = File(sourcePath);
    if (!await file.exists()) {
      throw const BackupException('备份文件不存在');
    }

    final Archive archive;
    try {
      archive = ZipDecoder().decodeBytes(await file.readAsBytes());
    } catch (_) {
      throw const BackupException('不是有效的备份文件，请选择 .mobak 文件');
    }

    final files = <String, List<int>>{};
    for (final entry in archive.files) {
      if (!entry.isFile) continue;
      final name = entry.name.replaceAll('\\', '/');
      if (name.startsWith('/') || name.split('/').contains('..')) {
        throw const BackupException('备份文件包含非法路径，已拒绝恢复');
      }
      final content = entry.content;
      if (content is List<int>) {
        files[name] = content;
      }
    }

    final manifestBytes = files['manifest.json'];
    if (manifestBytes == null) {
      throw const BackupException('备份文件缺少清单 manifest.json');
    }

    final BackupManifest manifest;
    try {
      final decoded = jsonDecode(utf8.decode(manifestBytes));
      if (decoded is! Map<String, dynamic>) {
        throw const FormatException();
      }
      manifest = BackupManifest.fromJson(decoded);
    } catch (_) {
      throw const BackupException('备份清单损坏，无法恢复');
    }

    if (manifest.formatVersion != supportedFormatVersion) {
      throw const BackupException('备份格式版本不受支持，请升级 App 后重试');
    }
    if (manifest.schemaVersion > 2) {
      throw const BackupException('备份来自更新版本的 App，当前版本无法恢复');
    }

    final databaseBytes = files['library.db'];
    if (databaseBytes == null) {
      throw const BackupException('备份文件缺少 library.db');
    }
    if (databaseBytes.length < 16 ||
        String.fromCharCodes(databaseBytes.take(15)) != 'SQLite format 3') {
      throw const BackupException('备份中的数据库文件已损坏');
    }

    for (final entry in manifest.checksums.entries) {
      final bytes = files[entry.key];
      if (bytes == null) {
        throw BackupException('备份缺少文件：${entry.key}');
      }
      final actual = sha256.convert(bytes).toString().toLowerCase();
      if (actual != entry.value.toLowerCase()) {
        throw BackupException('备份文件校验失败：${entry.key}');
      }
    }

    final attachments = <String, List<int>>{};
    for (final key in manifest.checksums.keys) {
      if (key.startsWith('attachments/')) {
        final bytes = files[key];
        if (bytes != null) {
          attachments[key] = bytes;
        }
      }
    }

    return BackupBundle(
      sourcePath: sourcePath,
      manifest: manifest,
      databaseBytes: databaseBytes,
      attachments: attachments,
    );
  }

  /// 覆盖恢复：整库替换。
  ///
  /// 调用方必须先关闭当前数据库连接。
  /// 为什么用“先改名旧文件、再换入新文件”的顺序：
  /// 改名是原子操作，失败时还能把旧文件改回来；
  /// 而直接删除旧文件再复制新文件，一旦中途失败，用户的数据就没了。
  Future<void> overwrite(BackupBundle bundle) async {
    final root = Directory(LibraryLocation.rootPath);
    await root.create(recursive: true);

    final staging = Directory('${root.path}/.restore_staging');
    if (await staging.exists()) {
      await staging.delete(recursive: true);
    }
    await staging.create(recursive: true);

    final stagedDb = File('${staging.path}/library.db');
    await stagedDb.writeAsBytes(bundle.databaseBytes, flush: true);

    final stagedAttachments = Directory('${staging.path}/attachments');
    await stagedAttachments.create(recursive: true);
    for (final entry in bundle.attachments.entries) {
      final name = entry.key.split('/').last;
      final target = File('${stagedAttachments.path}/$name');
      await target.writeAsBytes(entry.value, flush: true);
    }

    final currentDb = File('${root.path}/library.db');
    final currentAttachments = Directory('${root.path}/attachments');
    final oldDb = File('${root.path}/library.db.pre_restore');
    final oldAttachments = Directory('${root.path}/attachments.pre_restore');

    await _deleteIfExists(oldDb);
    await _deleteDirectoryIfExists(oldAttachments);

    var movedOldDb = false;
    var movedOldAttachments = false;
    try {
      // WAL/SHM 是旧数据库的日志，换库后必须一起删掉，否则会和新文件对不上。
      await _deleteIfExists(File('${root.path}/library.db-wal'));
      await _deleteIfExists(File('${root.path}/library.db-shm'));

      if (await currentDb.exists()) {
        await currentDb.rename(oldDb.path);
        movedOldDb = true;
      }
      if (await currentAttachments.exists()) {
        await currentAttachments.rename(oldAttachments.path);
        movedOldAttachments = true;
      }

      await stagedDb.rename(currentDb.path);
      await stagedAttachments.rename(currentAttachments.path);
    } catch (_) {
      // 回滚：把新文件清掉，把旧文件改回来。
      await _deleteIfExists(currentDb);
      await _deleteDirectoryIfExists(currentAttachments);
      if (movedOldDb && await oldDb.exists()) {
        await oldDb.rename(currentDb.path);
      }
      if (movedOldAttachments && await oldAttachments.exists()) {
        await oldAttachments.rename(currentAttachments.path);
      }
      throw const BackupException('恢复失败，现有资料库未被修改');
    } finally {
      await _deleteDirectoryIfExists(staging);
    }

    // 新库已经就位，旧文件可以删了。
    await _deleteIfExists(oldDb);
    await _deleteDirectoryIfExists(oldAttachments);
  }

  /// 合并恢复：保留现有数据，把备份内容补进来。
  ///
  /// 冲突规则（PRD）：
  /// - 消息按 message_id 去重，备份优先；
  /// - 分类按 lower(name) 复用，避免两个同名入口；
  /// - 附件按 attachment_id 去重，备份优先；如果备份里没有实际文件，
  ///   保留目标库已经下载好的文件。
  Future<RestoreMergeResult> merge(
    AppDatabase target,
    BackupBundle bundle,
  ) async {
    final temp = await Directory.systemTemp.createTemp('mo_restore_');
    final backupDbFile = File('${temp.path}/library.db');
    final copiedFiles = <File>[];
    AppDatabase? backupDb;

    try {
      await backupDbFile.writeAsBytes(bundle.databaseBytes, flush: true);
      backupDb = AppDatabase.atFile(backupDbFile);
      final backupTopics = await backupDb.select(backupDb.topics).get();
      final backupMessages = await backupDb.select(backupDb.messages).get();
      final backupAttachments =
          await backupDb.select(backupDb.attachments).get();

      final attachmentsFolder = Directory(LibraryLocation.attachmentsPath);
      await attachmentsFolder.create(recursive: true);

      var mergedMessages = 0;
      var mergedTopics = 0;
      var mergedAttachments = 0;

      await target.transaction(() async {
        // 1. 分类：先按名称找目标库已有分类，找不到再插入。
        final topicMap = <String, String>{};
        for (final topic in backupTopics) {
          final existing = await (target.select(target.topics)
                ..where((row) => row.name.lower().equals(topic.name.toLowerCase())))
              .getSingleOrNull();
          if (existing != null) {
            topicMap[topic.topicId] = existing.topicId;
            continue;
          }
          final existingById = await (target.select(target.topics)
                ..where((row) => row.topicId.equals(topic.topicId)))
              .getSingleOrNull();
          if (existingById != null) {
            topicMap[topic.topicId] = existingById.topicId;
            continue;
          }
          topicMap[topic.topicId] = topic.topicId;
          await target.into(target.topics).insert(
                TopicsCompanion.insert(
                  topicId: topic.topicId,
                  name: topic.name,
                  origin: Value(topic.origin),
                  createdAt: topic.createdAt,
                ),
              );
          mergedTopics++;
        }

        // 2. 消息：按 message_id 去重。seqNo 只是排序兜底，
        //    已有消息保留目标库的序号，避免插入后列表顺序跳动。
        var nextSeq = await _nextSeqNo(target);
        for (final message in backupMessages) {
          final existing = await (target.select(target.messages)
                ..where((row) => row.messageId.equals(message.messageId)))
              .getSingleOrNull();
          final mappedTopicId = message.topicId == null
              ? null
              : topicMap[message.topicId] ?? message.topicId;
          final mappedSuggestedId = message.suggestedTopicId == null
              ? null
              : topicMap[message.suggestedTopicId] ?? message.suggestedTopicId;

          if (existing == null) {
            await target.into(target.messages).insert(
                  MessagesCompanion.insert(
                    messageId: message.messageId,
                    seqNo: nextSeq++,
                    source: message.source,
                    type: message.type,
                    body: Value(message.body),
                    voiceTranscript: Value(message.voiceTranscript),
                    occurredAt: message.occurredAt,
                    createdAt: message.createdAt,
                    topicId: Value(mappedTopicId),
                    sortState: Value(message.sortState),
                    decision: Value(message.decision),
                    aiConfidence: Value(message.aiConfidence),
                    suggestedTopicId: Value(mappedSuggestedId),
                    suggestionReason: Value(message.suggestionReason),
                    reviewEnteredAt: Value(message.reviewEnteredAt),
                    reviewResolvedAt: Value(message.reviewResolvedAt),
                    wechatMsgId: Value(message.wechatMsgId),
                    attachmentSaved: Value(message.attachmentSaved),
                  ),
                );
          } else {
            await (target.update(target.messages)
                  ..where((row) => row.messageId.equals(message.messageId)))
                .write(
              MessagesCompanion(
                source: Value(message.source),
                type: Value(message.type),
                body: Value(message.body),
                voiceTranscript: Value(message.voiceTranscript),
                occurredAt: Value(message.occurredAt),
                createdAt: Value(message.createdAt),
                topicId: Value(mappedTopicId),
                sortState: Value(message.sortState),
                decision: Value(message.decision),
                aiConfidence: Value(message.aiConfidence),
                suggestedTopicId: Value(mappedSuggestedId),
                suggestionReason: Value(message.suggestionReason),
                reviewEnteredAt: Value(message.reviewEnteredAt),
                reviewResolvedAt: Value(message.reviewResolvedAt),
                wechatMsgId: Value(message.wechatMsgId),
              ),
            );
          }
          mergedMessages++;
        }

        // 3. 附件：按 attachment_id 去重。
        final touchedMessageIds = <String>{};
        for (final attachment in backupAttachments) {
          final existing = await (target.select(target.attachments)
                ..where((row) => row.attachmentId.equals(attachment.attachmentId)))
              .getSingleOrNull();

          final relativeKey =
              'attachments/${attachment.attachmentId}_${_safeFileName(attachment.fileName)}';
          final bytes = bundle.attachments[relativeKey];
          var localPath = existing?.localPath ?? '';

          if (bytes != null) {
            // 文件名加随机短串：同一条附件多次合并也不会覆盖既有文件。
            final suffix = _uuid.v4().substring(0, 8);
            final targetFile = File(
              '${attachmentsFolder.path}/${attachment.attachmentId}_$suffix'
              '_${_safeFileName(attachment.fileName)}',
            );
            await targetFile.writeAsBytes(bytes, flush: true);
            copiedFiles.add(targetFile);
            localPath = targetFile.path;
          }

          final saved = localPath.isNotEmpty || attachment.purgeState == 'purged';
          if (existing == null) {
            await target.into(target.attachments).insert(
                  AttachmentsCompanion.insert(
                    attachmentId: attachment.attachmentId,
                    messageId: attachment.messageId,
                    fileName: attachment.fileName,
                    mimeType: attachment.mimeType,
                    fileSize: bytes?.length ?? attachment.fileSize,
                    localPath: localPath,
                    checksum: attachment.checksum,
                    attachmentType: attachment.attachmentType,
                    cloudExpiresAt: Value(attachment.cloudExpiresAt),
                    purgeState: Value(attachment.purgeState),
                    createdAt: attachment.createdAt,
                  ),
                );
          } else {
            await (target.update(target.attachments)
                  ..where((row) =>
                      row.attachmentId.equals(attachment.attachmentId)))
                .write(
              AttachmentsCompanion(
                messageId: Value(attachment.messageId),
                fileName: Value(attachment.fileName),
                mimeType: Value(attachment.mimeType),
                fileSize: Value(bytes?.length ?? attachment.fileSize),
                localPath: Value(localPath),
                checksum: Value(attachment.checksum),
                attachmentType: Value(attachment.attachmentType),
                cloudExpiresAt: Value(attachment.cloudExpiresAt),
                purgeState: Value(attachment.purgeState),
                createdAt: Value(attachment.createdAt),
              ),
            );
          }

          await (target.update(target.messages)
                ..where((row) => row.messageId.equals(attachment.messageId)))
              .write(MessagesCompanion(attachmentSaved: Value(saved)));
          touchedMessageIds.add(attachment.messageId);
          mergedAttachments++;
        }

        // 一条消息可能有多个附件，必须等全部处理完再统一计算“是否都保存”，
        // 否则最后一个附件的状态会覆盖前面已经保存的结果。
        for (final messageId in touchedMessageIds) {
          final items = await (target.select(target.attachments)
                ..where((row) => row.messageId.equals(messageId)))
              .get();
          final allSaved = items.isNotEmpty &&
              items.every((item) =>
                  item.localPath.isNotEmpty || item.purgeState == 'purged');
          await (target.update(target.messages)
                ..where((row) => row.messageId.equals(messageId)))
              .write(MessagesCompanion(attachmentSaved: Value(allSaved)));
        }
      });

      // 合并成功后再删掉被替换的旧附件文件，避免占用双份空间。
      // 只删除位于当前资料库 attachments 目录内的文件。
      for (final attachment in backupAttachments) {
        final existing = await (target.select(target.attachments)
              ..where((row) => row.attachmentId.equals(attachment.attachmentId)))
            .getSingleOrNull();
        if (existing == null) continue;
        // 旧文件名格式是 <id>_<原文件名>；只清理同目录下的旧副本。
        final candidates = attachmentsFolder.listSync().whereType<File>().where(
              (file) =>
                  file.path.endsWith('/${attachment.attachmentId}_'
                      '${_safeFileName(attachment.fileName)}') &&
                  file.path != existing.localPath,
            );
        for (final file in candidates) {
          try {
            await file.delete();
          } catch (_) {
            // 文件可能正被其他页面打开，删不掉不影响数据正确性。
          }
        }
      }

      return RestoreMergeResult(
        messages: mergedMessages,
        topics: mergedTopics,
        attachments: mergedAttachments,
      );
    } on BackupException {
      for (final file in copiedFiles) {
        await _deleteIfExists(file);
      }
      rethrow;
    } catch (_) {
      for (final file in copiedFiles) {
        await _deleteIfExists(file);
      }
      throw const BackupException('合并失败，现有资料库未被修改');
    } finally {
      await backupDb?.close();
      await _deleteDirectoryIfExists(temp);
    }
  }

  Future<int> _nextSeqNo(AppDatabase db) async {
    final maxSeq = db.messages.seqNo.max();
    final query = db.selectOnly(db.messages)..addColumns([maxSeq]);
    final row = await query.getSingle();
    return (row.read(maxSeq) ?? 0) + 1;
  }

  String _safeFileName(String fileName) {
    final safe = fileName.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
    return safe.isEmpty ? 'attachment.bin' : safe;
  }

  Future<void> _deleteIfExists(File file) async {
    if (await file.exists()) {
      await file.delete();
    }
  }

  Future<void> _deleteDirectoryIfExists(Directory directory) async {
    if (await directory.exists()) {
      await directory.delete(recursive: true);
    }
  }
}
