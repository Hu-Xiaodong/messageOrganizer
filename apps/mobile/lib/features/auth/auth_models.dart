// 登录流程用到的数据模型。
//
// 每个类对应服务端一个接口的返回结构；
// 字段名使用小驼峰，在 fromJson 里映射成服务端的下划线命名。

class CaptchaChallenge {
  const CaptchaChallenge({
    required this.token,
    required this.image,
    required this.width,
    required this.height,
    required this.pieceSize,
    required this.pieceTop,
    required this.expiresInSeconds,
  });

  final String token;
  final String image;
  final int width;
  final int height;
  final int pieceSize;
  final int pieceTop;
  final int expiresInSeconds;

  factory CaptchaChallenge.fromJson(Map<String, dynamic> json) {
    return CaptchaChallenge(
      token: json['token'] as String,
      image: json['image'] as String,
      width: json['width'] as int,
      height: json['height'] as int,
      pieceSize: json['piece_size'] as int,
      pieceTop: json['piece_top'] as int,
      expiresInSeconds: json['expires_in_seconds'] as int,
    );
  }
}

class UserProfile {
  const UserProfile({
    required this.userId,
    required this.email,
    required this.displayName,
    required this.createdAt,
  });

  final String userId;
  final String? email;
  final String? displayName;
  final DateTime createdAt;

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      userId: json['user_id'] as String,
      email: json['email'] as String?,
      displayName: json['display_name'] as String?,
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }

  String get displayText => displayName ?? email ?? '已登录用户';
}

class LoginResult {
  const LoginResult({
    required this.token,
    required this.expiresAt,
    required this.user,
    required this.isNewUser,
  });

  final String token;
  final DateTime expiresAt;
  final UserProfile user;
  final bool isNewUser;

  factory LoginResult.fromJson(Map<String, dynamic> json) {
    return LoginResult(
      token: json['token'] as String,
      expiresAt: DateTime.parse(json['expires_at'] as String),
      user: UserProfile.fromJson(json['user'] as Map<String, dynamic>),
      isNewUser: json['is_new_user'] as bool,
    );
  }
}

class SessionCheckResult {
  const SessionCheckResult({required this.user, required this.expiresAt});

  final UserProfile user;
  final DateTime expiresAt;

  factory SessionCheckResult.fromJson(Map<String, dynamic> json) {
    final session = json['session'] as Map<String, dynamic>;
    return SessionCheckResult(
      user: UserProfile.fromJson(json['user'] as Map<String, dynamic>),
      expiresAt: DateTime.parse(session['expires_at'] as String),
    );
  }
}

class SendCodeResult {
  const SendCodeResult({
    required this.cooldownSeconds,
    required this.expiresInSeconds,
    required this.maskedEmail,
  });

  final int cooldownSeconds;
  final int expiresInSeconds;
  final String maskedEmail;

  factory SendCodeResult.fromJson(Map<String, dynamic> json) {
    return SendCodeResult(
      cooldownSeconds: json['cooldown_seconds'] as int,
      expiresInSeconds: json['expires_in_seconds'] as int,
      maskedEmail: json['masked_email'] as String,
    );
  }
}
