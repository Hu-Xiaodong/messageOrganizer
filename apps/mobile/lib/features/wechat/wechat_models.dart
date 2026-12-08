// 微信收件相关的数据模型。
//
// 字段与服务端 modules/wechat/schemas.py 的 BindingStatusResponse 一一对应，
// 服务端字段是下划线命名，这里在 fromJson 里转换。

class WechatBindingStatus {
  const WechatBindingStatus({
    required this.status,
    required this.botId,
    required this.qrPayload,
    required this.qrExpiresAt,
    required this.testMessageText,
    required this.verifyDeadline,
    required this.boundAt,
    required this.rateLimitedUntil,
    required this.verifyTimeoutMinutes,
    required this.devToolsEnabled,
  });

  final String status;
  final String? botId;
  final String? qrPayload;
  final DateTime? qrExpiresAt;
  final String? testMessageText;
  final DateTime? verifyDeadline;
  final DateTime? boundAt;
  final DateTime? rateLimitedUntil;
  final int verifyTimeoutMinutes;
  final bool devToolsEnabled;

  /// 是否处于“收件暂停”（限流未恢复）状态。
  bool get isRateLimited =>
      rateLimitedUntil != null && rateLimitedUntil!.isAfter(DateTime.now());

  /// 是否需要在页面停留期间持续查询状态。
  bool get needsPolling => status == 'qr_wait' || status == 'pending_verify';

  factory WechatBindingStatus.fromJson(Map<String, dynamic> json) {
    return WechatBindingStatus(
      status: json['status'] as String? ?? 'unbound',
      botId: json['bot_id'] as String?,
      qrPayload: json['qr_payload'] as String?,
      qrExpiresAt: _parseTime(json['qr_expires_at']),
      testMessageText: json['test_message_text'] as String?,
      verifyDeadline: _parseTime(json['verify_deadline']),
      boundAt: _parseTime(json['bound_at']),
      rateLimitedUntil: _parseTime(json['rate_limited_until']),
      verifyTimeoutMinutes: json['verify_timeout_minutes'] as int? ?? 30,
      devToolsEnabled: json['dev_tools_enabled'] as bool? ?? false,
    );
  }

  static DateTime? _parseTime(dynamic value) {
    if (value is! String || value.isEmpty) {
      return null;
    }
    return DateTime.parse(value).toLocal();
  }
}
