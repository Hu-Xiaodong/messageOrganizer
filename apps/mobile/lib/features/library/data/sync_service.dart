import '../../../core/network/api_client.dart';
import 'sync_models.dart';
import 'messages_api.dart';
import 'message_repository.dart';

/// 一次同步的结果摘要，用于页面提示“拉到几条、上报几条”。
class SyncSummary {
  const SyncSummary({
    required this.pulled,
    required this.uploaded,
    required this.pendingCount,
  });

  final int pulled;
  final int uploaded;
  final int pendingCount;
}

/// 同步引擎。
///
/// 顺序非常重要：先上报离线队列，再拉取服务端数据。
/// 如果反过来，服务端还没收到用户刚做的归类决定，旧状态会先把本地覆盖，
/// 用户就会看到“刚归好的消息又回到未归类”。
///
/// 拉取使用服务端返回的 next_since + next_after_id 游标，循环到 has_more=false。
/// 不用“每次全量拉取”是为了让消息多时首次之后只传变化部分。
class MessageSyncService {
  MessageSyncService(this._repository, this._api);

  final MessageRepository _repository;
  final MessagesApi _api;

  Future<SyncSummary> sync({required String userId}) async {
    var uploaded = 0;

    // 1. 上报离线队列。成功后立刻从队列移除，失败则保留，等下次再试。
    final pendingItems = await _repository.readOutbox();
    for (final pending in pendingItems) {
      try {
        final result = await _api.decide(
          messageId: pending.messageId,
          action: pending.action,
          topicId: pending.topicId,
          topicName: pending.topicName,
          clientTopicId: pending.clientTopicId,
        );
        await _repository.upsertRemotePage(
          SyncPage(
            messages: [result.message],
            topics: result.topic == null ? const [] : [result.topic!],
            nextSince: null,
            nextAfterId: null,
            hasMore: false,
            serverTime: DateTime.now().toUtc(),
          ),
        );
        await _repository.removeOutbox(pending.messageId);
        uploaded++;
      } on ApiException catch (error) {
        // 服务端已经找不到这条消息（例如换了账号、消息被删除）：
        // 继续重试只会永远卡住整个同步队列，直接丢弃这一条。
        if (error.statusCode == 404) {
          await _repository.removeOutbox(pending.messageId);
          continue;
        }
        rethrow;
      }
    }

    // 2. 拉取增量。游标按用户分别保存，换账号登录不会复用别人的位置。
    final cursor = await _repository.readSyncCursor(userId);
    DateTime? since = cursor.since == null ? null : DateTime.tryParse(cursor.since!);
    String? afterId = cursor.afterId;

    var pulled = 0;
    var pageCount = 0;
    var hasMore = true;
    while (hasMore && pageCount < 20) {
      final page = await _api.sync(since: since, afterId: afterId);
      final remaining = await _repository.readOutbox();
      final skipIds = remaining.map((item) => item.messageId).toSet();
      pulled += await _repository.upsertRemotePage(page, skipMessageIds: skipIds);

      since = page.nextSince;
      afterId = page.nextAfterId;
      await _repository.saveSyncCursor(
        userId,
        since: since?.toUtc().toIso8601String(),
        afterId: afterId,
      );
      hasMore = page.hasMore;
      pageCount++;
    }

    final pendingCount = (await _repository.readOutbox()).length;
    return SyncSummary(
      pulled: pulled,
      uploaded: uploaded,
      pendingCount: pendingCount,
    );
  }
}
