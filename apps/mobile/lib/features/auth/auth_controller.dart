import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/auth/token_store.dart';
import '../../core/network/api_client.dart';
import 'auth_api.dart';
import 'auth_models.dart';

/// 登录态。
///
/// 只保存“当前用户是谁”和“会话什么时候到期”。
/// 令牌本身保存在系统安全存储里，不放进内存状态，减少泄露面。
class AuthState {
  const AuthState({this.user, this.expiresAt});

  const AuthState.anonymous()
      : user = null,
        expiresAt = null;

  final UserProfile? user;
  final DateTime? expiresAt;

  bool get isAuthenticated => user != null;
}

final tokenStoreProvider = Provider<TokenStore>((ref) => TokenStore());

final apiClientProvider = Provider<ApiClient>(
  (ref) => ApiClient(ref.watch(tokenStoreProvider)),
);

final authApiProvider = Provider<AuthApi>(
  (ref) => AuthApi(ref.watch(apiClientProvider), ref.watch(tokenStoreProvider)),
);

/// 全局登录控制器。
///
/// Riverpod 的 AsyncNotifier 适合“启动时要异步恢复登录态”的场景：
/// build() 返回一个 Future，页面可以显示加载中、成功、失败三种状态。
final authControllerProvider =
    AsyncNotifierProvider<AuthController, AuthState>(AuthController.new);

class AuthController extends AsyncNotifier<AuthState> {
  AuthApi get _api => ref.read(authApiProvider);
  TokenStore get _store => ref.read(tokenStoreProvider);

  @override
  Future<AuthState> build() async {
    return _restore();
  }

  Future<AuthState> _restore() async {
    try {
      final token = await _store.readToken();
      if (token == null || token.isEmpty) {
        return const AuthState.anonymous();
      }

      // 本机有令牌还不够：令牌可能过期或被服务端撤销，必须问一次服务端。
      final session = await _api.verifySession();
      return AuthState(user: session.user, expiresAt: session.expiresAt);
    } catch (_) {
      // 网络失败也当作未登录，但不清除令牌：
      // 用户断网时打开 App，不应该被迫重新登录；下次联网再校验。
      try {
        final token = await _store.readToken();
        if (token == null) {
          return const AuthState.anonymous();
        }
      } catch (_) {
        // 安全存储不可用时，只能按未登录处理。
      }
      return const AuthState.anonymous();
    }
  }

  Future<LoginResult> login({
    required String email,
    required String code,
  }) async {
    final result = await _api.login(email: email, code: code);
    await _store.writeToken(result.token);
    state = AsyncData(
      AuthState(user: result.user, expiresAt: result.expiresAt),
    );
    return result;
  }

  Future<void> logout() async {
    try {
      await _api.logout();
    } catch (_) {
      // 服务端不可达也要退出本地登录态；服务端令牌会在 180 天后过期。
    }
    await _store.clearToken();
    state = const AsyncData(AuthState.anonymous());
  }

  Future<void> refresh() async {
    state = const AsyncLoading();
    state = await AsyncValue.guard(_restore);
  }
}
