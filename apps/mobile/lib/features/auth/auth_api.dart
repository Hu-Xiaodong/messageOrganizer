import 'dart:io';
import 'dart:math';

import '../../core/auth/token_store.dart';
import '../../core/network/api_client.dart';
import 'auth_models.dart';

/// 登录相关的接口调用。
///
/// 这里只做“拼请求、解析返回值”，不处理界面提示。
/// 页面拿到异常后自己决定弹什么文案。
class AuthApi {
  AuthApi(this._client, this._tokenStore);

  final ApiClient _client;
  final TokenStore _tokenStore;

  Future<CaptchaChallenge> issueCaptcha({String? email}) async {
    final payload = <String, dynamic>{};
    if (email != null) {
      payload['email'] = email;
    }
    final json = await _client.post('/api/v1/auth/captcha', data: payload);
    return CaptchaChallenge.fromJson(json);
  }

  Future<bool> verifyCaptcha({
    required String token,
    required int offsetX,
    String? email,
  }) async {
    final payload = <String, dynamic>{
      'token': token,
      'offset_x': offsetX,
    };
    if (email != null) {
      payload['email'] = email;
    }
    final json = await _client.post(
      '/api/v1/auth/captcha/verify',
      data: payload,
    );
    return json['verified'] as bool? ?? false;
  }

  Future<SendCodeResult> sendCode({
    required String email,
    required String captchaToken,
    required String requestId,
  }) async {
    final json = await _client.post(
      '/api/v1/auth/code',
      data: {
        'email': email,
        'captcha_token': captchaToken,
        'request_id': requestId,
        'agreed_terms': true,
      },
    );
    return SendCodeResult.fromJson(json);
  }

  Future<LoginResult> login({
    required String email,
    required String code,
  }) async {
    final anonId = await _ensureAnonId();
    final platform = Platform.isIOS ? 'ios' : 'android';

    final json = await _client.post(
      '/api/v1/auth/login',
      data: {
        'email': email,
        'code': code,
        'device': {
          'anon_id': anonId,
          'platform': platform,
          'app_version': '0.1.0',
        },
        'user_agent': 'MessageOrganizer/0.1.0 ($platform)',
      },
    );
    return LoginResult.fromJson(json);
  }

  Future<SessionCheckResult> verifySession() async {
    final json = await _client.post('/api/v1/auth/session/verify');
    return SessionCheckResult.fromJson(json);
  }

  Future<void> logout() async {
    await _client.post('/api/v1/auth/session/logout');
  }

  /// 获取或生成设备匿名标识。
  ///
  /// 用途：服务端用它判断“同一台手机”，而不是每次登录都新增一条设备记录。
  /// 生成方式：16 个安全随机字节转成 32 位十六进制字符串。
  /// 不使用随机数库的普通 Random，因为它可预测。
  Future<String> _ensureAnonId() async {
    final existing = await _tokenStore.readAnonId();
    if (existing != null && existing.length >= 8) {
      return existing;
    }

    final random = Random.secure();
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    final anonId = bytes
        .map((value) => value.toRadixString(16).padLeft(2, '0'))
        .join();
    await _tokenStore.writeAnonId(anonId);
    return anonId;
  }
}

/// 生成发送验证码的幂等键。
///
/// 格式：时间戳 + 随机十六进制。总长度不超过服务端限制的 64 字符。
/// 作用：用户连点或网络重试时带同一个编号，服务端只发一封邮件。
String generateRequestId() {
  final random = Random.secure();
  final suffix = List<int>.generate(8, (_) => random.nextInt(256))
      .map((value) => value.toRadixString(16).padLeft(2, '0'))
      .join();
  return 'req_${DateTime.now().millisecondsSinceEpoch}_$suffix';
}
