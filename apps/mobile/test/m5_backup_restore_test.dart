import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/core/database/library_location.dart';
import 'package:message_organizer/features/library/data/backup_service.dart';
import 'package:message_organizer/features/library/data/message_repository.dart';
import 'package:message_organizer/features/library/data/restore_service.dart';

/// M5 备份与恢复的端到端测试。
///
/// 用真实的临时目录和真实的 SQLite 文件，验证：
/// - 备份能生成可校验的 .mobak；
/// - 覆盖恢复能整库替换；
/// - 合并恢复按 message_id 去重，备份内容优先，分类按名称复用。
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late Directory root;
  late AppDatabase db;

  Future<void> useRoot(String path) async {
    await Directory(path).create(recursive: true);
    LibraryLocation.apply(
      LibraryLocationConfig(rootPath: path, libraryId: 'test-library'),
    );
    db = AppDatabase(rootPath: path);
  }

  Future<void> seedMessage(
    String messageId, {
    required String body,
    required String topicId,
    required String topicName,
  }) async {
    final now = DateTime.now().toUtc().toIso8601String();
    await db.into(db.topics).insertOnConflictUpdate(
          TopicsCompanion.insert(
            topicId: topicId,
            name: topicName,
            origin: const Value('manual'),
            createdAt: now,
          ),
        );
    await db.into(db.messages).insertOnConflictUpdate(
          MessagesCompanion.insert(
            messageId: messageId,
            seqNo: messageId.hashCode,
            source: 'local',
            type: 'text',
            body: Value(body),
            occurredAt: now,
            createdAt: now,
            topicId: Value(topicId),
            sortState: const Value('manual_sorted'),
          ),
        );
  }

  setUp(() async {
    root = await Directory.systemTemp.createTemp('mo_m5_flow_');
  });

  tearDown(() async {
    try {
      await db.close();
    } catch (_) {}
    await root.delete(recursive: true);
  });

  test('备份 → 覆盖恢复：整库替换且附件文件可用', () async {
    await useRoot('${root.path}/source');
    await seedMessage('m1', body: '备份内容', topicId: 't1', topicName: '工作');

    final attachmentFile =
        File('${LibraryLocation.attachmentsPath}/a1_note.txt');
    await attachmentFile.parent.create(recursive: true);
    await attachmentFile.writeAsString('hello m5');
    final checksum = sha256.convert(await attachmentFile.readAsBytes()).toString();

    await db.into(db.attachments).insert(
          AttachmentsCompanion.insert(
            attachmentId: 'a1',
            messageId: 'm1',
            fileName: 'note.txt',
            mimeType: 'text/plain',
            fileSize: 8,
            localPath: attachmentFile.path,
            checksum: checksum,
            attachmentType: 'document',
            createdAt: DateTime.now().toUtc().toIso8601String(),
          ),
        );

    final repository = MessageRepository(db);
    final backup = await BackupService(db, repository)
        .createBackup(appVersion: 'test');
    expect(await File(backup.filePath).exists(), isTrue);

    const service = RestoreService();
    final bundle = await service.inspect(backup.filePath);
    await db.close();

    final targetPath = '${root.path}/target';
    LibraryLocation.apply(
      LibraryLocationConfig(rootPath: targetPath, libraryId: 'test-library'),
    );
    await service.overwrite(bundle);

    db = AppDatabase(rootPath: targetPath);
    final repositoryAfter = MessageRepository(db);
    expect(await repositoryAfter.countMessages(), 1);
    final attachments = await repositoryAfter.allAttachments();
    expect(attachments, hasLength(1));
    expect(await File(attachments.single.localPath).readAsString(), 'hello m5');
  });

  test('备份 → 合并恢复：消息备份优先，分类按名称复用', () async {
    await useRoot('${root.path}/merge_source');
    await seedMessage('m1', body: '备份版本', topicId: 't1', topicName: '工作');
    await seedMessage('m2', body: '备份独有', topicId: 't1', topicName: '工作');

    final repository = MessageRepository(db);
    final backup = await BackupService(db, repository)
        .createBackup(appVersion: 'test');
    const service = RestoreService();
    final bundle = await service.inspect(backup.filePath);
    await db.close();

    final targetPath = '${root.path}/merge_target';
    await useRoot(targetPath);
    // 目标库：同名分类但 ID 不同；m1 内容较旧；另有 m3 必须保留。
    await seedMessage('local-topic', body: '本地版本', topicId: 'local-topic-id', topicName: '工作');
    await seedMessage('m3', body: '本机独有', topicId: 'local-topic-id', topicName: '工作');

    final targetRepository = MessageRepository(db);
    final result = await service.merge(db, bundle);
    expect(result.messages, 2);

    final messages = await targetRepository.allMessages();
    final byId = {for (final item in messages) item.messageId: item};
    expect(byId['m1']?.body, '备份版本');
    expect(byId['m2']?.body, '备份独有');
    expect(byId['m3']?.body, '本机独有');
    expect(byId['m1']?.topicId, 'local-topic-id');

    final topics = await targetRepository.allTopics();
    expect(topics.where((item) => item.name == '工作'), hasLength(1));
  });
}
