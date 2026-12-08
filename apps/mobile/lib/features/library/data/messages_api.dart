import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../auth/auth_controller.dart';
import 'sync_models.dart';

/// 消息同步接口的调用封装。
///
/// 页面不直接拼 HTTP 请求，接口路径或字段变化只改这一个文件。
/// 所有请求都会自动带上登录令牌（由 ApiClient 的拦截器统一处理）。
class MessagesApi {
  MessagesApi(this._client);

  final ApiClient _client;

  Future<SyncPage> sync({
    DateTime? since,
    String? afterId,
    int limit = 200,
  }) async {
    final query = <String, dynamic>{'limit': limit};
    if (since != null) {
      // toIso8601String 对 UTC 时间会带 Z，服务端能明确知道这是 UTC。
      query['since'] = since.toUtc().toIso8601String();
    }
    if (afterId != null) {
      query['after_id'] = afterId;
    }
    final json = await _client.get('/api/v1/messages/sync', query: query);
    return SyncPage.fromJson(json);
  }

  Future<SyncDecisionResult> decide({
    required String messageId,
    required String action,
    String? topicId,
    String? topicName,
    String? clientTopicId,
  }) async {
    final json = await _client.post(
      '/api/v1/messages/$messageId/decision',
      data: {
        'action': action,
        'topic_id': ?topicId,
        'topic_name': ?topicName,
        'client_topic_id': ?clientTopicId,
      },
    );
    return SyncDecisionResult.fromJson(json);
  }

  Future<SyncDecisionResult> restore(String messageId) async {
    final json = await _client.post('/api/v1/messages/$messageId/restore');
    return SyncDecisionResult.fromJson(json);
  }
}

final messagesApiProvider = Provider<MessagesApi>(
  (ref) => MessagesApi(ref.watch(apiClientProvider)),
);
