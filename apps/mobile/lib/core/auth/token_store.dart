import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// 登录令牌的安全存储。
///
/// 为什么不存 SharedPreferences：
/// SharedPreferences 是明文文件，手机被 root 或备份被导出时令牌会泄露。
/// flutter_secure_storage 在安卓上使用 Keystore 加密，在苹果上使用 Keychain，
/// 系统负责保护密钥，应用卸载后通常会被清除。
class TokenStore {
  TokenStore();

  static const _tokenKey = 'mo_user_token';
  static const _anonIdKey = 'mo_anon_id';

  final FlutterSecureStorage _storage = const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
  );

  Future<String?> readToken() => _storage.read(key: _tokenKey);

  Future<void> writeToken(String token) =>
      _storage.write(key: _tokenKey, value: token);

  Future<void> clearToken() => _storage.delete(key: _tokenKey);

  Future<String?> readAnonId() => _storage.read(key: _anonIdKey);

  Future<void> writeAnonId(String anonId) =>
      _storage.write(key: _anonIdKey, value: anonId);
}
