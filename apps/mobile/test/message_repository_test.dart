import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/features/library/data/message_repository.dart';
import 'package:message_organizer/features/library/data/sync_models.dart';

/// 本地仓库测试：使用内存 SQLite，不碰真实资料库。
///
/// 覆盖三件关键规则：
/// 1. 新增本机内容会进入消息列表，带分类时直接归好类；
/// 2. 微信消息落库后，四动作更新本地状态并进入离线队列；
/// 3. 不归类后马上恢复，离线队列里的两条动作会互相抵消，避免服务端报错。
void main() {
  late AppDatabase database;
  late MessageRepository repository;

  setUp(() {
    database = AppDatabase.forTesting(NativeDatabase.memory());
    repository = MessageRepository(database);
  });

  tearDown(() async {
    await database.close();
  });

  test('新增本机内容并按分类保存', () async {
    final topic = await repository.createTopic('书房布置');
    final messageId = await repository.addLocalEntry(
      body: '书架深度做到 32 厘米',
      topicId: topic.topicId,
    );

    final message = await repository.getMessage(messageId);
    expect(message, isNotNull);
    expect(message!.source, 'local');
    expect(message.topicId, topic.topicId);
    expect(message.sortState, 'manual_sorted');
    expect(message.attachmentSaved, false);

    final all = await repository.watchAllMessages().first;
    expect(all.length, 1);
    expect(all.first.body, '书架深度做到 32 厘米');
  });

  test('微信消息确认建议后进入离线队列', () async {
    final topic = await repository.createTopic('显示器选购');
    const messageId = '11111111-1111-4111-8111-111111111111';
    final now = DateTime.utc(2026, 12, 3, 2, 30);

    await repository.upsertRemotePage(
      SyncPage(
        messages: [
          RemoteMessage(
            messageId: messageId,
            wechatMsgId: 'wx-1',
            msgType: 1,
            body: '27 英寸那款降了 200 元，但没写型号',
            voiceTranscript: null,
            occurredAt: now,
            createdAt: now,
            updatedAt: now,
            sortState: 'review',
            decision: null,
            topicId: null,
            topicName: null,
            aiConfidence: 0.62,
            suggestedTopicId: topic.topicId,
            suggestedTopicName: topic.name,
            suggestionReason: '尺寸符合条件，但缺少型号',
            reviewEnteredAt: now,
            reviewResolvedAt: null,
            attachments: const [],
          ),
        ],
        topics: [
          RemoteTopic(
            topicId: topic.topicId,
            name: topic.name,
            origin: 'manual',
            createdAt: now,
          ),
        ],
        nextSince: now,
        nextAfterId: messageId,
        hasMore: false,
        serverTime: now,
      ),
    );

    final message = await repository.getMessage(messageId);
    expect(message, isNotNull);
    await repository.decideAccept(message!);

    final updated = await repository.getMessage(messageId);
    expect(updated!.sortState, 'manual_sorted');
    expect(updated.decision, 'accept');
    expect(updated.topicId, topic.topicId);

    final outbox = await repository.readOutbox();
    expect(outbox.length, 1);
    expect(outbox.first.action, 'accept');
  });

  test('离线不归类后恢复会抵消队列动作', () async {
    const messageId = '22222222-2222-4222-8222-222222222222';
    final now = DateTime.utc(2026, 12, 3, 3, 30);

    await repository.upsertRemotePage(
      SyncPage(
        messages: [
          RemoteMessage(
            messageId: messageId,
            wechatMsgId: 'wx-2',
            msgType: 1,
            body: '这款也可以',
            voiceTranscript: null,
            occurredAt: now,
            createdAt: now,
            updatedAt: now,
            sortState: 'review',
            decision: null,
            topicId: null,
            topicName: null,
            aiConfidence: 0.3,
            suggestedTopicId: null,
            suggestedTopicName: null,
            suggestionReason: null,
            reviewEnteredAt: now,
            reviewResolvedAt: null,
            attachments: const [],
          ),
        ],
        topics: const [],
        nextSince: now,
        nextAfterId: messageId,
        hasMore: false,
        serverTime: now,
      ),
    );

    final message = await repository.getMessage(messageId);
    await repository.decideIgnore(message!);
    expect((await repository.readOutbox()).single.action, 'ignore');

    final ignored = await repository.getMessage(messageId);
    await repository.restore(ignored!);

    final restored = await repository.getMessage(messageId);
    expect(restored!.sortState, 'pending_ai');
    expect(restored.decision, isNull);
    expect(await repository.readOutbox(), isEmpty);
  });

  test('同名的本地分类会合并到服务端分类 ID', () async {
    final localTopic = await repository.createTopic('工作');
    final now = DateTime.utc(2026, 12, 3, 4);
    const remoteTopicId = '33333333-3333-4333-8333-333333333333';

    await repository.upsertRemotePage(
      SyncPage(
        messages: const [],
        topics: [
          RemoteTopic(
            topicId: remoteTopicId,
            name: '工作',
            origin: 'ai',
            createdAt: now,
          ),
        ],
        nextSince: now,
        nextAfterId: null,
        hasMore: false,
        serverTime: now,
      ),
    );

    final topics = await repository.watchTopics().first;
    expect(topics.where((topic) => topic.name == '工作').length, 1);
    expect(topics.first.topicId, remoteTopicId);
    expect(topics.any((topic) => topic.topicId == localTopic.topicId), isFalse);
  });
}
