import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart';
import 'package:uuid/uuid.dart';

import '../../../core/database/app_database.dart';
import '../../../core/database/library_location.dart';
import 'sync_models.dart';

/// 用户在新增内容页选中的一个附件。
///
/// 文件选择插件可能给路径，也可能给内存字节（不同平台不一样），
/// 所以两个字段都允许为空，但至少有一个必须有值。
class AttachmentDraft {
  const AttachmentDraft({
    required this.fileName,
    this.path,
    this.bytes,
    this.mimeType,
    this.attachmentType,
  });

  final String fileName;
  final String? path;
  final List<int>? bytes;
  final String? mimeType;
  final String? attachmentType;
}

/// 离线队列里的一条人工决定。
///
/// 设备先改本地库，再把动作放进队列；联网后按顺序上报。
/// 这样断网时也能整理消息，不会因为接口失败把用户卡住。
class PendingDecision {
  const PendingDecision({
    required this.messageId,
    required this.action,
    this.topicId,
    this.topicName,
    this.clientTopicId,
    required this.createdAt,
  });

  final String messageId;
  final String action;
  final String? topicId;
  final String? topicName;
  final String? clientTopicId;
  final String createdAt;

  Map<String, dynamic> toJson() => {
        'message_id': messageId,
        'action': action,
        if (topicId != null) 'topic_id': topicId,
        if (topicName != null) 'topic_name': topicName,
        if (clientTopicId != null) 'client_topic_id': clientTopicId,
        'created_at': createdAt,
      };

  factory PendingDecision.fromJson(Map<String, dynamic> json) {
    return PendingDecision(
      messageId: json['message_id'] as String,
      action: json['action'] as String,
      topicId: json['topic_id'] as String?,
      topicName: json['topic_name'] as String?,
      clientTopicId: json['client_topic_id'] as String?,
      createdAt: json['created_at'] as String? ?? '',
    );
  }
}

/// 本地资料库的数据访问层。
///
/// 页面不直接写 SQL，所有“消息怎么排序、决定怎么落库、附件怎么保存”
/// 都集中在这里。这样换 UI 不会影响数据规则，也方便单独测试。
class MessageRepository {
  MessageRepository(this._db);

  final AppDatabase _db;
  static const _uuid = Uuid();

  static const _outboxKey = 'outbox_decisions';
  static const _libraryCreatedAtKey = 'library_created_at';
  static const _libraryIdKey = 'library_id';
  static const _lastSyncKey = 'last_sync_at';
  static const _lastBackupKey = 'last_backup_at';
  static const _autoDownloadKey = 'auto_download';
  static const _retentionReminderPrefix = 'retention_reminder_';

  // ===== 响应式查询 =====

  /// 消息页：全部消息，按发生时间倒序。
  /// 同一时间戳用 seqNo 倒序兜底，保证顺序稳定。
  Stream<List<MessageRow>> watchAllMessages() {
    final query = _db.select(_db.messages)
      ..orderBy([
        (row) => OrderingTerm(expression: row.occurredAt, mode: OrderingMode.desc),
        (row) => OrderingTerm(expression: row.seqNo, mode: OrderingMode.desc),
      ]);
    return query.watch();
  }

  Stream<List<AttachmentRow>> watchAttachments() {
    final query = _db.select(_db.attachments)
      ..orderBy([(row) => OrderingTerm(expression: row.createdAt)]);
    return query.watch();
  }

  Stream<List<TopicRow>> watchTopics() {
    final query = _db.select(_db.topics)
      ..orderBy([(row) => OrderingTerm(expression: row.createdAt)]);
    return query.watch();
  }

  Future<MessageRow?> getMessage(String messageId) {
    return (_db.select(_db.messages)
          ..where((row) => row.messageId.equals(messageId)))
        .getSingleOrNull();
  }

  // ===== 新增本机内容 =====

  /// 保存一条本机新增内容。
  ///
  /// 事务保证“消息行 + 附件行”一起成功：不会出现有消息没附件，
  /// 或者有附件但列表里没有消息的中间状态。
  Future<String> addLocalEntry({
    required String body,
    String? topicId,
    List<AttachmentDraft> attachments = const [],
  }) async {
    final text = body.trim();
    if (text.isEmpty && attachments.isEmpty) {
      throw ArgumentError('请填写内容或添加附件');
    }
    if (text.length > 5000) {
      throw ArgumentError('内容最多 5000 个字符');
    }

    final preparedFiles = <_PreparedAttachment>[];
    final writtenPaths = <String>[];
    try {
      for (final draft in attachments) {
        final prepared = await _saveAttachmentFile(draft);
        preparedFiles.add(prepared);
        if (prepared.localPath.isNotEmpty) {
          writtenPaths.add(prepared.localPath);
        }
      }

      final messageId = _uuid.v4();
      final now = DateTime.now().toUtc().toIso8601String();
      final type = _localMessageType(text, preparedFiles);

      await _db.transaction(() async {
        final seqNo = await _nextSeqNo();
        await _db.into(_db.messages).insert(
              MessagesCompanion.insert(
                messageId: messageId,
                seqNo: seqNo,
                source: 'local',
                type: type,
                body: Value(text.isEmpty ? null : text),
                occurredAt: now,
                createdAt: now,
                topicId: Value(topicId),
                sortState: Value(topicId == null ? 'pending_ai' : 'manual_sorted'),
                attachmentSaved: Value(preparedFiles.isNotEmpty),
              ),
            );

        for (final item in preparedFiles) {
          await _db.into(_db.attachments).insert(
                AttachmentsCompanion.insert(
                  attachmentId: item.attachmentId,
                  messageId: messageId,
                  fileName: item.fileName,
                  mimeType: item.mimeType,
                  fileSize: item.fileSize,
                  localPath: item.localPath,
                  checksum: item.checksum,
                  attachmentType: item.attachmentType,
                  createdAt: now,
                ),
              );
        }

        await _upsertMeta(_libraryCreatedAtKey, now);
      });

      return messageId;
    } catch (_) {
      // 数据库写入失败时删掉已经复制到资料库目录的文件，避免产生孤儿文件。
      for (final path in writtenPaths) {
        try {
          await File(path).delete();
        } catch (_) {
          // 文件可能已经被其他进程删除，忽略即可。
        }
      }
      rethrow;
    }
  }

  String _localMessageType(String text, List<_PreparedAttachment> attachments) {
    if (attachments.isEmpty) {
      if (text.startsWith('http://') || text.startsWith('https://')) {
        return 'link';
      }
      return 'text';
    }
    final first = attachments.first;
    if (first.attachmentType == 'image') return 'image';
    if (first.attachmentType == 'video') return 'video';
    return 'file';
  }

  Future<int> _nextSeqNo() async {
    final maxSeq = _db.messages.seqNo.max();
    final query = _db.selectOnly(_db.messages)..addColumns([maxSeq]);
    final row = await query.getSingle();
    return (row.read(maxSeq) ?? 0) + 1;
  }

  Future<_PreparedAttachment> _saveAttachmentFile(AttachmentDraft draft) async {
    final bytes = draft.bytes ??
        (draft.path == null ? null : await File(draft.path!).readAsBytes());
    if (bytes == null) {
      throw ArgumentError('无法读取附件 ${draft.fileName}');
    }

    final attachmentsFolder = Directory(LibraryLocation.attachmentsPath);
    await attachmentsFolder.create(recursive: true);

    final attachmentId = _uuid.v4();
    final safeName = draft.fileName.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
    final target = File('${attachmentsFolder.path}/${attachmentId}_$safeName');
    await target.writeAsBytes(bytes, flush: true);

    return _PreparedAttachment(
      attachmentId: attachmentId,
      fileName: draft.fileName,
      mimeType: draft.mimeType ?? _guessMimeType(draft.fileName),
      fileSize: bytes.length,
      localPath: target.path,
      checksum: sha256.convert(bytes).toString(),
      attachmentType:
          draft.attachmentType ?? _guessAttachmentType(draft.fileName, draft.mimeType),
    );
  }

  // ===== 分类 =====

  /// 新建本机分类。同名（不区分大小写）时直接复用已有分类。
  Future<TopicRow> createTopic(String name) async {
    final clean = name.trim();
    if (clean.isEmpty) {
      throw ArgumentError('分类名称不能为空');
    }
    if (clean.length > 28) {
      throw ArgumentError('分类名称最多 28 个字符');
    }

    final existing = await (_db.select(_db.topics)
          ..where((row) => row.name.lower().equals(clean.toLowerCase())))
        .getSingleOrNull();
    if (existing != null) {
      return existing;
    }

    final topic = TopicRow(
      topicId: _uuid.v4(),
      name: clean,
      origin: 'manual',
      createdAt: DateTime.now().toUtc().toIso8601String(),
    );
    await _db.into(_db.topics).insert(topic);
    return topic;
  }

  // ===== 未归类四动作 =====

  Future<void> decideAccept(MessageRow message) async {
    final suggestedId = message.suggestedTopicId;
    if (suggestedId == null) {
      throw StateError('这条消息没有 AI 建议');
    }
    await _applyDecision(
      message: message,
      action: 'accept',
      topicId: suggestedId,
      sortState: 'manual_sorted',
    );
  }

  Future<void> decideReselect(MessageRow message, TopicRow topic) async {
    await _applyDecision(
      message: message,
      action: 'reselect',
      topicId: topic.topicId,
      sortState: 'manual_sorted',
    );
  }

  Future<TopicRow> decideNewTopic(MessageRow message, String name) async {
    final topic = await createTopic(name);
    await _applyDecision(
      message: message,
      action: 'new_topic',
      topicId: topic.topicId,
      sortState: 'manual_sorted',
      topicName: topic.name,
      clientTopicId: topic.topicId,
    );
    return topic;
  }

  Future<void> decideIgnore(MessageRow message) async {
    await _applyDecision(
      message: message,
      action: 'ignore',
      topicId: null,
      sortState: 'ignored',
    );
  }

  /// 撤销“不归类”。只有已置为 ignored 的消息才能恢复。
  Future<void> restore(MessageRow message) async {
    if (message.decision != 'ignore') {
      throw StateError('只有已不归类的消息可以恢复');
    }
    final nextState =
        message.suggestedTopicId == null ? 'pending_ai' : 'review';
    await (_db.update(_db.messages)
          ..where((row) => row.messageId.equals(message.messageId)))
        .write(
      MessagesCompanion(
        decision: const Value(null),
        sortState: Value(nextState),
        reviewResolvedAt: const Value(null),
      ),
    );

    if (message.source == 'wechat') {
      await _enqueueDecision(
        PendingDecision(
          messageId: message.messageId,
          action: 'restore',
          createdAt: DateTime.now().toUtc().toIso8601String(),
        ),
      );
    }
  }

  Future<void> _applyDecision({
    required MessageRow message,
    required String action,
    required String? topicId,
    required String sortState,
    String? topicName,
    String? clientTopicId,
  }) async {
    final now = DateTime.now().toUtc().toIso8601String();
    await (_db.update(_db.messages)
          ..where((row) => row.messageId.equals(message.messageId)))
        .write(
      MessagesCompanion(
        topicId: Value(topicId),
        sortState: Value(sortState),
        decision: Value(action),
        reviewResolvedAt: Value(now),
      ),
    );

    if (message.source == 'wechat') {
      await _enqueueDecision(
        PendingDecision(
          messageId: message.messageId,
          action: action,
          topicId: action == 'ignore' ? null : topicId,
          topicName: topicName,
          clientTopicId: clientTopicId,
          createdAt: now,
        ),
      );
    }
  }

  // ===== 离线队列 =====

  Future<List<PendingDecision>> readOutbox() async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_outboxKey)))
        .getSingleOrNull();
    if (row == null || row.value.isEmpty) {
      return [];
    }
    try {
      final decoded = jsonDecode(row.value) as List<dynamic>;
      return decoded
          .map((item) => PendingDecision.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (_) {
      // 元信息损坏时按空队列处理，不能让整个同步永远失败。
      return [];
    }
  }

  Future<void> removeOutbox(String messageId) async {
    final items = await readOutbox();
    items.removeWhere((item) => item.messageId == messageId);
    await _writeOutbox(items);
  }

  Future<void> _enqueueDecision(PendingDecision pending) async {
    final items = await readOutbox();
    final existingIndex =
        items.indexWhere((item) => item.messageId == pending.messageId);

    if (pending.action == 'restore' && existingIndex >= 0) {
      final previous = items[existingIndex];
      if (previous.action == 'ignore') {
        // 服务端还没收到 ignore，本地就恢复成待审核了：
        // 两条动作互相抵消，直接从队列删除，避免服务端“恢复一条没忽略过的消息”报错。
        items.removeAt(existingIndex);
        await _writeOutbox(items);
        return;
      }
    }

    // 同一条消息只保留最后一次决定：断网时连续改选，最终状态才是用户想要的。
    items.removeWhere((item) => item.messageId == pending.messageId);
    items.add(pending);
    await _writeOutbox(items);
  }

  Future<void> _writeOutbox(List<PendingDecision> items) async {
    await _upsertMeta(
      _outboxKey,
      jsonEncode(items.map((item) => item.toJson()).toList()),
    );
  }

  Future<void> _upsertMeta(String key, String value) async {
    await _db.into(_db.libraryMeta).insertOnConflictUpdate(
          LibraryMetaCompanion.insert(key: key, value: value),
        );
  }

  Future<DateTime?> readLastSyncAt() async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_lastSyncKey)))
        .getSingleOrNull();
    if (row == null) return null;
    return DateTime.tryParse(row.value)?.toLocal();
  }

  Future<void> _saveLastSyncAt(DateTime time) async {
    await _upsertMeta(_lastSyncKey, time.toUtc().toIso8601String());
  }

  // ===== 同步游标 =====

  Future<({String? since, String? afterId})> readSyncCursor(String userId) async {
    final sinceRow = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals('sync_since_$userId')))
        .getSingleOrNull();
    final afterRow = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals('sync_after_$userId')))
        .getSingleOrNull();
    return (since: sinceRow?.value, afterId: afterRow?.value);
  }

  Future<void> saveSyncCursor(
    String userId, {
    required String? since,
    required String? afterId,
  }) async {
    if (since != null) {
      await _upsertMeta('sync_since_$userId', since);
    }
    if (afterId != null) {
      await _upsertMeta('sync_after_$userId', afterId);
    }
    await _saveLastSyncAt(DateTime.now());
  }

  // ===== 服务端数据落库 =====

  /// 把一页服务端消息写入本地库。
  ///
  /// skipMessageIds：离线队列里还没上报的消息。它们以本地人工决定为准，
  /// 不能用服务端旧状态覆盖，否则用户会看到自己刚做的归类“又变回去了”。
  Future<int> upsertRemotePage(SyncPage page, {Set<String> skipMessageIds = const {}}) async {
    var changed = 0;
    await _db.transaction(() async {
      for (final topic in page.topics) {
        await _upsertRemoteTopic(topic);
      }

      for (final remote in page.messages) {
        if (skipMessageIds.contains(remote.messageId)) {
          continue;
        }
        await _upsertRemoteMessage(remote);
        changed++;
      }
    });
    return changed;
  }

  Future<void> _upsertRemoteTopic(RemoteTopic topic) async {
    // 服务端与设备端都允许“新建分类”，极端情况下可能各自建了同名但 ID 不同的分类。
    // 本地 topics 对名称做了唯一索引，直接插入会失败。
    // 这里以服务端分类为准：把本地旧分类下的消息迁移到服务端 ID，再删除旧分类。
    // 这样不会产生两个同名入口，也不会丢消息归属。
    final existingById = await (_db.select(_db.topics)
          ..where((row) => row.topicId.equals(topic.topicId)))
        .getSingleOrNull();
    if (existingById == null) {
      final existingByName = await (_db.select(_db.topics)
            ..where((row) => row.name.lower().equals(topic.name.toLowerCase())))
          .getSingleOrNull();
      if (existingByName != null) {
        await (_db.update(_db.messages)
              ..where((row) => row.topicId.equals(existingByName.topicId)))
            .write(MessagesCompanion(topicId: Value(topic.topicId)));
        await (_db.update(_db.messages)
              ..where((row) => row.suggestedTopicId.equals(existingByName.topicId)))
            .write(MessagesCompanion(suggestedTopicId: Value(topic.topicId)));
        await (_db.delete(_db.topics)
              ..where((row) => row.topicId.equals(existingByName.topicId)))
            .go();
      }
    }

    await _db.into(_db.topics).insertOnConflictUpdate(
          TopicsCompanion.insert(
            topicId: topic.topicId,
            name: topic.name,
            origin: Value(topic.origin),
            createdAt: topic.createdAt.toIso8601String(),
          ),
        );
  }

  Future<void> _upsertRemoteMessage(RemoteMessage remote) async {
    final existing = await getMessage(remote.messageId);
    final seqNo = existing?.seqNo ?? await _nextSeqNo();

    await _db.into(_db.messages).insertOnConflictUpdate(
          MessagesCompanion.insert(
            messageId: remote.messageId,
            seqNo: seqNo,
            source: 'wechat',
            type: remote.localType,
            body: Value(remote.body),
            voiceTranscript: Value(remote.voiceTranscript),
            occurredAt: remote.occurredAt.toIso8601String(),
            createdAt: remote.createdAt.toIso8601String(),
            topicId: Value(remote.topicId),
            sortState: Value(remote.sortState),
            decision: Value(remote.decision),
            aiConfidence: Value(remote.aiConfidence),
            suggestedTopicId: Value(remote.suggestedTopicId),
            suggestionReason: Value(remote.suggestionReason),
            reviewEnteredAt: Value(remote.reviewEnteredAt?.toIso8601String()),
            reviewResolvedAt: Value(remote.reviewResolvedAt?.toIso8601String()),
            wechatMsgId: Value(remote.wechatMsgId),
            attachmentSaved: Value(existing?.attachmentSaved ?? false),
          ),
        );

    for (final attachment in remote.attachments) {
      final existingAttachment = await (_db.select(_db.attachments)
            ..where((row) => row.attachmentId.equals(attachment.attachmentId)))
          .getSingleOrNull();
      await _db.into(_db.attachments).insertOnConflictUpdate(
            AttachmentsCompanion.insert(
              attachmentId: attachment.attachmentId,
              messageId: remote.messageId,
              fileName: attachment.fileName,
              mimeType: attachment.mimeType,
              // 已下载到本机时保留本机大小；没下载时用服务端元数据。
              fileSize: existingAttachment?.localPath.isNotEmpty == true
                  ? existingAttachment!.fileSize
                  : attachment.fileSize,
              localPath: existingAttachment?.localPath ?? '',
              // 服务端给出的是文件真实 SHA-256，下载后要拿它比对；
              // 本机已有下载结果时保留本机校验值（理论上两者一致）。
              checksum: existingAttachment?.localPath.isNotEmpty == true
                  ? existingAttachment!.checksum
                  : attachment.checksum,
              attachmentType: attachment.attachmentType,
              cloudExpiresAt: Value(attachment.expiresAt.toIso8601String()),
              purgeState: Value(attachment.purgeState),
              createdAt: existingAttachment?.createdAt ??
                  DateTime.now().toUtc().toIso8601String(),
            ),
          );
    }
    await _refreshAttachmentSaved(remote.messageId);
  }

  /// 重新计算一条消息的“附件是否都已保存到本机”。
  ///
  /// 为什么不在下载时直接把消息标记为 true：
  /// 一条消息可能有多个附件，只下载了第一个就置 true，
  /// 界面会误以为全部保存完成。统一按“所有附件都有 localPath”计算。
  Future<void> _refreshAttachmentSaved(String messageId) async {
    final items = await (_db.select(_db.attachments)
          ..where((row) => row.messageId.equals(messageId)))
        .get();
    if (items.isEmpty) return;
    final allSaved = items.every(
      (item) => item.localPath.isNotEmpty || item.purgeState == 'purged',
    );
    await (_db.update(_db.messages)
          ..where((row) => row.messageId.equals(messageId)))
        .write(MessagesCompanion(attachmentSaved: Value(allSaved)));
  }

  // ===== 附件下载与本地保存 =====

  /// 尚未保存到本机、且云端还没清理的附件。
  ///
  /// 包括 active 和 soft_deleted：
  /// 14–21 天的软删除附件仍然可以下载，不能因为内部状态变了就漏掉。
  ///
  /// 按云端到期时间从早到晚排序：快过期的先下载，
  /// 避免网络慢时先下了一堆新附件，最老的反而过期了。
  Stream<List<AttachmentRow>> watchPendingAttachments() {
    final query = _db.select(_db.attachments)
      ..where((row) =>
          row.localPath.equals('') & row.purgeState.equals('purged').not())
      ..orderBy([
        (row) => OrderingTerm(
              expression: row.cloudExpiresAt,
              mode: OrderingMode.asc,
              nulls: NullsOrder.last,
            ),
      ]);
    return query.watch();
  }

  Future<List<AttachmentRow>> pendingAttachments() {
    return (_db.select(_db.attachments)
          ..where((row) =>
              row.localPath.equals('') & row.purgeState.equals('purged').not())
          ..orderBy([
            (row) => OrderingTerm(
                  expression: row.cloudExpiresAt,
                  mode: OrderingMode.asc,
                  nulls: NullsOrder.last,
                ),
          ]))
        .get();
  }

  /// 下载成功后写入本地路径与校验值。
  Future<void> markAttachmentDownloaded({
    required String attachmentId,
    required String localPath,
    required String checksum,
    required int fileSize,
  }) async {
    await _db.transaction(() async {
      final row = await (_db.select(_db.attachments)
            ..where((item) => item.attachmentId.equals(attachmentId)))
          .getSingleOrNull();
      if (row == null) return;

      await (_db.update(_db.attachments)
            ..where((item) => item.attachmentId.equals(attachmentId)))
          .write(
        AttachmentsCompanion(
          localPath: Value(localPath),
          checksum: Value(checksum),
          fileSize: Value(fileSize),
        ),
      );
      await _refreshAttachmentSaved(row.messageId);
    });
  }

  Future<AttachmentRow?> getAttachment(String attachmentId) {
    return (_db.select(_db.attachments)
          ..where((row) => row.attachmentId.equals(attachmentId)))
        .getSingleOrNull();
  }

  /// 服务端返回 410 时，把本地状态同步成已过期。
  ///
  /// 为什么不等下一次同步：
  /// 用户可能长期不打开同步，但界面一刷新就应该显示“已过期”，
  /// 不能还留着一个永远点不动的下载按钮。
  Future<void> markAttachmentPurged(String attachmentId) async {
    await _db.transaction(() async {
      final row = await getAttachment(attachmentId);
      if (row == null) return;
      await (_db.update(_db.attachments)
            ..where((item) => item.attachmentId.equals(attachmentId)))
          .write(const AttachmentsCompanion(purgeState: Value('purged')));
      await _refreshAttachmentSaved(row.messageId);
    });
  }

  // ===== 本地存储设置 =====

  /// 自动下载默认开启（PRD 2.12.7）。Meta 里没有记录时返回 true。
  Future<bool> isAutoDownloadEnabled() async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_autoDownloadKey)))
        .getSingleOrNull();
    return row?.value != '0';
  }

  Stream<bool> watchAutoDownload() {
    return (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_autoDownloadKey)))
        .watchSingleOrNull()
        .map((row) => row?.value != '0');
  }

  Future<void> setAutoDownload(bool enabled) {
    return _upsertMeta(_autoDownloadKey, enabled ? '1' : '0');
  }

  Future<DateTime?> readLastBackupAt() async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_lastBackupKey)))
        .getSingleOrNull();
    if (row == null) return null;
    return DateTime.tryParse(row.value)?.toLocal();
  }

  Future<void> setLastBackupAt(DateTime time) {
    return _upsertMeta(_lastBackupKey, time.toUtc().toIso8601String());
  }

  Stream<DateTime?> watchLastBackupAt() {
    return (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_lastBackupKey)))
        .watchSingleOrNull()
        .map((row) =>
            row == null ? null : DateTime.tryParse(row.value)?.toLocal());
  }

  /// 资料库 ID。引导文件里已经生成，这里同步一份到数据库，
  /// 备份 manifest 与恢复记录都从数据库读，避免两处不一致。
  Future<String> ensureLibraryId(String fallback) async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals(_libraryIdKey)))
        .getSingleOrNull();
    if (row != null && row.value.isNotEmpty) return row.value;
    await _upsertMeta(_libraryIdKey, fallback);
    return fallback;
  }

  Future<int> countMessages() async {
    final count = _db.messages.messageId.count();
    final query = _db.selectOnly(_db.messages)..addColumns([count]);
    return (await query.getSingle()).read(count) ?? 0;
  }

  Future<int> countAttachments() async {
    final count = _db.attachments.attachmentId.count();
    final query = _db.selectOnly(_db.attachments)..addColumns([count]);
    return (await query.getSingle()).read(count) ?? 0;
  }

  Future<List<AttachmentRow>> allAttachments() {
    return _db.select(_db.attachments).get();
  }

  Future<List<MessageRow>> allMessages() {
    return _db.select(_db.messages).get();
  }

  Future<List<TopicRow>> allTopics() {
    return _db.select(_db.topics).get();
  }

  // ===== 提醒去重 =====

  /// 读取某类提醒上次弹出的时间（毫秒时间戳）。
  Future<DateTime?> readReminderAt(String key) async {
    final row = await (_db.select(_db.libraryMeta)
          ..where((item) => item.key.equals('$_retentionReminderPrefix$key')))
        .getSingleOrNull();
    if (row == null) return null;
    final millis = int.tryParse(row.value);
    if (millis == null) return null;
    return DateTime.fromMillisecondsSinceEpoch(millis);
  }

  Future<void> saveReminderAt(String key, DateTime time) {
    return _upsertMeta(
      '$_retentionReminderPrefix$key',
      '${time.millisecondsSinceEpoch}',
    );
  }

  // ===== 备份 / 恢复记录 =====

  Future<void> insertBackupRecord(BackupRecordsCompanion record) async {
    await _db.into(_db.backupRecords).insert(record);
  }

  Future<void> insertRestoreRecord(RestoreRecordsCompanion record) async {
    await _db.into(_db.restoreRecords).insert(record);
  }

  /// 数据库做检查点：把 WAL 日志里的数据合并回 library.db。
  ///
  /// SQLite 默认使用 WAL 模式：新写入先追加到 library.db-wal，
  /// 直接复制 library.db 可能漏掉最近的数据。
  /// TRUNCATE 表示合并后把 WAL 文件清空，保证复制到单一文件即可。
  Future<void> checkpoint() async {
    await _db.customStatement('PRAGMA wal_checkpoint(TRUNCATE)');
  }
}

class _PreparedAttachment {
  const _PreparedAttachment({
    required this.attachmentId,
    required this.fileName,
    required this.mimeType,
    required this.fileSize,
    required this.localPath,
    required this.checksum,
    required this.attachmentType,
  });

  final String attachmentId;
  final String fileName;
  final String mimeType;
  final int fileSize;
  final String localPath;
  final String checksum;
  final String attachmentType;
}

String _guessMimeType(String fileName) {
  final lower = fileName.toLowerCase();
  if (lower.endsWith('.png')) return 'image/png';
  if (lower.endsWith('.jpg') || lower.endsWith('.jpeg')) return 'image/jpeg';
  if (lower.endsWith('.gif')) return 'image/gif';
  if (lower.endsWith('.webp')) return 'image/webp';
  if (lower.endsWith('.pdf')) return 'application/pdf';
  if (lower.endsWith('.mp3')) return 'audio/mpeg';
  if (lower.endsWith('.m4a')) return 'audio/mp4';
  if (lower.endsWith('.wav')) return 'audio/wav';
  if (lower.endsWith('.mp4')) return 'video/mp4';
  if (lower.endsWith('.mov')) return 'video/quicktime';
  if (lower.endsWith('.txt')) return 'text/plain';
  if (lower.endsWith('.md')) return 'text/markdown';
  return 'application/octet-stream';
}

String _guessAttachmentType(String fileName, String? mimeType) {
  final mime = (mimeType ?? _guessMimeType(fileName)).toLowerCase();
  if (mime.startsWith('image/')) return 'image';
  if (mime.startsWith('video/')) return 'video';
  if (mime.startsWith('audio/')) return 'audio';
  if (mime.contains('pdf') ||
      mime.contains('word') ||
      mime.contains('excel') ||
      mime.contains('text') ||
      mime.contains('markdown')) {
    return 'document';
  }
  return 'other';
}
