// 微信收件接口调用。
//
// 页面只负责展示与交互，所有请求细节集中在这里，
// 以后接口路径或字段变化，只需要改这一个文件。

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import '../auth/auth_controller.dart';
import 'wechat_models.dart';

class WechatApi {
  WechatApi(this._client);

  final ApiClient _client;

  Future<WechatBindingStatus> fetchStatus() async {
    final json = await _client.get('/api/v1/wechat/binding');
    return WechatBindingStatus.fromJson(json);
  }

  Future<WechatBindingStatus> startBinding() async {
    final json = await _client.post('/api/v1/wechat/binding/start');
    return WechatBindingStatus.fromJson(json);
  }

  Future<WechatBindingStatus> cancelBinding() async {
    final json = await _client.post('/api/v1/wechat/binding/cancel');
    return WechatBindingStatus.fromJson(json);
  }

  Future<WechatBindingStatus> disconnect() async {
    final json = await _client.post('/api/v1/wechat/binding/disconnect');
    return WechatBindingStatus.fromJson(json);
  }

  Future<WechatBindingStatus> regenerateTestMessage() async {
    final json = await _client.post(
      '/api/v1/wechat/binding/test-message/regenerate',
    );
    return WechatBindingStatus.fromJson(json);
  }

  // ===== 开发调试接口，只在 fake 适配器 + 非生产环境可用 =====

  Future<void> devConfirm() async {
    await _client.post('/api/v1/wechat/dev/confirm');
  }

  Future<void> devSendMessage({
    required String body,
    String? wechatMsgId,
  }) async {
    await _client.post(
      '/api/v1/wechat/dev/message',
      data: {
        'body': body,
        'wechat_msg_id': ?wechatMsgId,
      },
    );
  }

  Future<void> devAuthInvalid() async {
    await _client.post('/api/v1/wechat/dev/auth-invalid');
  }

  Future<void> devRateLimit() async {
    await _client.post('/api/v1/wechat/dev/rate-limit');
  }
}

final wechatApiProvider = Provider<WechatApi>(
  (ref) => WechatApi(ref.watch(apiClientProvider)),
);

/// 设置页用的绑定状态摘要。
///
/// 未登录时返回 null，页面显示“登录后可绑定”；
/// 已登录时请求一次服务端，拿到当前状态。
final wechatStatusProvider = FutureProvider.autoDispose<WechatBindingStatus?>(
  (ref) async {
    final auth = ref.watch(authControllerProvider).valueOrNull;
    if (auth?.isAuthenticated != true) {
      return null;
    }
    return ref.watch(wechatApiProvider).fetchStatus();
  },
);
