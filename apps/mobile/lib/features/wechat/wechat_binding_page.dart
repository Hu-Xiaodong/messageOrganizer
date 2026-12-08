import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import '../../core/theme/app_tokens.dart';
import '../../shared/widgets/settings_sub_header.dart';
import '../auth/auth_controller.dart';
import '../auth/login_page.dart';
import 'wechat_api.dart';
import 'wechat_models.dart';

/// 微信收件绑定页。
///
/// 状态机与 PRD 2.5 一致：
/// 未登录 → 未绑定 → 等待在微信确认 → 已绑定待验证 → 收件正常；
/// 二维码过期、授权失效、限流暂停都有独立展示与出口。
///
/// 页面停留期间每 3 秒查询一次服务端状态（不是长轮询），
/// 长轮询由服务端 worker 负责，手机被回收也不会中断收件。
class WechatBindingPage extends ConsumerStatefulWidget {
  const WechatBindingPage({super.key});

  @override
  ConsumerState<WechatBindingPage> createState() => _WechatBindingPageState();
}

class _WechatBindingPageState extends ConsumerState<WechatBindingPage> {
  WechatBindingStatus? _status;
  bool _authenticated = false;
  bool _loading = true;
  bool _busy = false;
  String? _error;

  Timer? _pollTimer;
  Timer? _tickTimer;

  @override
  void initState() {
    super.initState();
    // 每秒刷新一次倒计时文本；只在页面可见时运行，dispose 时取消。
    _tickTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) {
        setState(() {});
      }
    });
    _load();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _tickTimer?.cancel();
    super.dispose();
  }

  Future<void> _load({bool silent = false}) async {
    final auth = ref.read(authControllerProvider).valueOrNull;
    if (auth?.isAuthenticated != true) {
      if (!mounted) {
        return;
      }
      setState(() {
        _authenticated = false;
        _loading = false;
      });
      return;
    }

    if (!silent) {
      setState(() => _loading = true);
    }
    try {
      final status = await ref.read(wechatApiProvider).fetchStatus();
      if (!mounted) {
        return;
      }
      setState(() {
        _authenticated = true;
        _status = status;
        _error = null;
        _loading = false;
      });
      _syncPolling();
    } on ApiException catch (error) {
      if (!mounted) {
        return;
      }
      setState(() {
        _error = error.message;
        _loading = false;
      });
    }
  }

  /// 只有“等待确认”和“待验证”需要页面持续查询；其余状态是稳定的。
  void _syncPolling() {
    if (_status?.needsPolling == true) {
      _pollTimer ??= Timer.periodic(const Duration(seconds: 3), (_) {
        _load(silent: true);
      });
    } else {
      _pollTimer?.cancel();
      _pollTimer = null;
    }
  }

  Future<void> _runAction(
    Future<WechatBindingStatus> Function() action, {
    String? successMessage,
  }) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final status = await action();
      if (!mounted) {
        return;
      }
      setState(() => _status = status);
      _syncPolling();
      ref.invalidate(wechatStatusProvider);
      if (successMessage != null) {
        _showMessage(successMessage);
      }
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _runDev(Future<void> Function() action, String message) async {
    try {
      await action();
      _showMessage(message);
    } on ApiException catch (error) {
      _showMessage(error.message);
    }
  }

  void _showMessage(String text) {
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _openLogin() async {
    await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => const LoginPage()),
    );
    await _load();
  }

  Future<void> _confirmDisconnect() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('断开微信收件'),
        content: const Text('断开后将停止接收新消息。本机已保存的消息仍可查看。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('确认断开'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      await _runAction(
        () => ref.read(wechatApiProvider).disconnect(),
        successMessage: '已断开微信收件',
      );
    }
  }

  Future<void> _simulateIncomingMessage() async {
    final controller = TextEditingController(
      text: _status?.testMessageText ?? '演示消息',
    );
    final body = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('模拟微信消息'),
        content: TextField(
          controller: controller,
          autofocus: true,
          maxLines: 3,
          decoration: const InputDecoration(
            labelText: '消息内容',
            helperText: '待验证状态下，输入测试文本可推进到「收件正常」',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () =>
                Navigator.of(dialogContext).pop(controller.text.trim()),
            child: const Text('发送'),
          ),
        ],
      ),
    );
    if (body == null || body.isEmpty) {
      return;
    }
    await _runDev(
      () => ref.read(wechatApiProvider).devSendMessage(body: body),
      '已投递模拟消息，等待服务端轮询入库',
    );
  }

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    return Scaffold(
      backgroundColor: AppTokens.paper,
      body: SafeArea(
        bottom: false,
        child: RefreshIndicator(
          onRefresh: () => _load(),
          child: ListView(
            padding: EdgeInsets.zero,
            children: [
              const SettingsSubHeader(title: '微信收件', backLabel: '设置'),
              Padding(
                padding: EdgeInsets.fromLTRB(gutter, 14, gutter, 32),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (_error != null) ...[
                      _ErrorBanner(message: _error!),
                      const SizedBox(height: 12),
                    ],
                    if (_loading)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 80),
                        child: Center(child: CircularProgressIndicator()),
                      )
                    else ...[
                      _StatusHeader(
                        authenticated: _authenticated,
                        status: _status,
                      ),
                      const SizedBox(height: 12),
                      _buildBody(context),
                      if (_status?.devToolsEnabled == true) ...[
                        const SizedBox(height: 12),
                        _buildDevPanel(context),
                      ],
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildBody(BuildContext context) {
    if (!_authenticated) {
      return _ActionCard(
        description: '登录 App 后，可以连接微信 ClawBot。',
        children: [
          FilledButton(
            onPressed: _busy ? null : _openLogin,
            child: const Text('登录 App'),
          ),
        ],
      );
    }

    final status = _status;
    switch (status?.status) {
      case 'unbound':
        return _ActionCard(
          description: '绑定后，发给微信 ClawBot 的内容可以在消息页查看。',
          children: [
            FilledButton(
              onPressed: _busy
                  ? null
                  : () => _runAction(
                        () => ref.read(wechatApiProvider).startBinding(),
                      ),
              child: const Text('绑定微信收件'),
            ),
          ],
        );

      case 'qr_wait':
        return _QrWaitCard(
          payload: status!.qrPayload ?? '',
          expiresAt: status.qrExpiresAt,
          busy: _busy,
          onCancel: () => _runAction(
            () => ref.read(wechatApiProvider).cancelBinding(),
            successMessage: '已取消绑定',
          ),
          onDevConfirm: status.devToolsEnabled
              ? () => _runDev(
                    () => ref.read(wechatApiProvider).devConfirm(),
                    '已模拟微信确认，正在等待服务端推进状态',
                  )
              : null,
        );

      case 'qr_expired':
        return _ActionCard(
          description: '获取新的二维码后，可以继续扫码。',
          children: [
            FilledButton(
              onPressed: _busy
                  ? null
                  : () => _runAction(
                        () => ref.read(wechatApiProvider).startBinding(),
                      ),
              child: const Text('重新获取二维码'),
            ),
            TextButton(
              onPressed: _busy
                  ? null
                  : () => _runAction(
                        () => ref.read(wechatApiProvider).cancelBinding(),
                        successMessage: '已取消绑定',
                      ),
              child: const Text('取消'),
            ),
          ],
        );

      case 'pending_verify':
        return _PendingCard(
          status: status!,
          busy: _busy,
          onCopy: () async {
            final text = status.testMessageText ?? '';
            await Clipboard.setData(ClipboardData(text: text));
            _showMessage('测试消息已复制');
          },
          onRegenerate: () => _runAction(
            () => ref.read(wechatApiProvider).regenerateTestMessage(),
            successMessage: '已生成新的测试消息',
          ),
          onDisconnect: _confirmDisconnect,
          onDevSend: status.devToolsEnabled
              ? () => _runDev(
                    () => ref.read(wechatApiProvider).devSendMessage(
                          body: status.testMessageText ?? '收件测试 1000',
                        ),
                    '已模拟发送测试消息，等待轮询匹配',
                  )
              : null,
        );

      case 'active':
        return _ActiveCard(
          status: status!,
          busy: _busy,
          onDisconnect: _confirmDisconnect,
        );

      case 'expired':
        return _ActionCard(
          description: '微信授权已失效，重新授权后可以继续收件。',
          children: [
            FilledButton(
              onPressed: _busy
                  ? null
                  : () => _runAction(
                        () => ref.read(wechatApiProvider).startBinding(),
                      ),
              child: const Text('重新授权'),
            ),
            TextButton(
              onPressed: _busy ? null : _confirmDisconnect,
              child: const Text('断开微信收件'),
            ),
          ],
        );

      default:
        return _ActionCard(
          description: '暂时无法获取绑定状态，请下拉刷新。',
          children: const [],
        );
    }
  }

  Widget _buildDevPanel(BuildContext context) {
    final status = _status;
    return Container(
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 16),
        shape: const Border(),
        collapsedShape: const Border(),
        leading: const Icon(
          Icons.developer_mode_outlined,
          size: 20,
          color: AppTokens.secondary,
        ),
        title: const Text(
          '开发调试（仅本地模拟）',
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
        ),
        subtitle: const Text(
          '真实环境由微信事件驱动，不提供这些按钮',
          style: AppTokens.caption,
        ),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (status?.status == 'qr_wait')
                OutlinedButton(
                  onPressed: () => _runDev(
                    () => ref.read(wechatApiProvider).devConfirm(),
                    '已模拟微信确认',
                  ),
                  child: const Text('模拟微信确认'),
                ),
              if (status?.status == 'pending_verify')
                OutlinedButton(
                  onPressed: () => _runDev(
                    () => ref.read(wechatApiProvider).devSendMessage(
                          body: status!.testMessageText ?? '收件测试 1000',
                        ),
                    '已模拟发送测试消息',
                  ),
                  child: const Text('模拟发送测试消息'),
                ),
              if (status?.status == 'active') ...[
                OutlinedButton(
                  onPressed: _simulateIncomingMessage,
                  child: const Text('模拟收到一条消息'),
                ),
                OutlinedButton(
                  onPressed: () => _runDev(
                    () => ref.read(wechatApiProvider).devAuthInvalid(),
                    '已模拟授权失效，约 10 秒后显示需重新授权',
                  ),
                  child: const Text('模拟授权失效'),
                ),
                OutlinedButton(
                  onPressed: () => _runDev(
                    () => ref.read(wechatApiProvider).devRateLimit(),
                    '已模拟 -14 限流，下一次轮询将暂停 1 小时',
                  ),
                  child: const Text('模拟 -14 限流'),
                ),
              ],
            ],
          ),
        ],
      ),
    );
  }
}

/// 状态头部：图标 + 当前状态 + bot 脱敏标识。
class _StatusHeader extends StatelessWidget {
  const _StatusHeader({required this.authenticated, required this.status});

  final bool authenticated;
  final WechatBindingStatus? status;

  @override
  Widget build(BuildContext context) {
    final (title, _, color) = _headerStyle();
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 10),
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // 原型用“彩色圆点 + 状态文字”，不用大图标块。
          Row(
            children: [
              Container(
                width: 7,
                height: 7,
                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              ),
              const SizedBox(width: 7),
              Text(
                title,
                style: const TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w700,
                  color: AppTokens.ink,
                ),
              ),
            ],
          ),
          if (status?.botId != null) ...[
            const SizedBox(height: 4),
            Text('连接标识 ${status!.botId}', style: AppTokens.caption),
          ],
        ],
      ),
    );
  }

  (String, IconData, Color) _headerStyle() {
    if (!authenticated) {
      return ('未登录', Icons.lock_outline, AppTokens.secondary);
    }
    switch (status?.status) {
      case 'qr_wait':
        return ('等待在微信确认', Icons.qr_code_2, AppTokens.accent);
      case 'qr_expired':
        return ('二维码已过期', Icons.qr_code_scanner, AppTokens.amber);
      case 'pending_verify':
        return ('已绑定 · 待验证', Icons.mark_email_unread_outlined, AppTokens.amber);
      case 'active':
        if (status?.isRateLimited == true) {
          return ('收件暂停', Icons.pause_circle_outline, AppTokens.amber);
        }
        return ('收件正常', Icons.check_circle_outline, AppTokens.green);
      case 'expired':
        return ('需重新授权', Icons.link_off, AppTokens.danger);
      default:
        return ('未绑定', Icons.chat_bubble_outline, AppTokens.amber);
    }
  }
}

/// 内容卡片：白底、16 圆角、16 内边距，按钮区在说明下方。
class _ActionCard extends StatelessWidget {
  const _ActionCard({required this.description, required this.children});

  final String description;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            description,
            style: const TextStyle(
              fontSize: 14,
              color: AppTokens.ink,
              height: 1.5,
            ),
          ),
          if (children.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(spacing: 8, runSpacing: 8, children: children),
          ],
        ],
      ),
    );
  }
}

/// 二维码等待卡片。
class _QrWaitCard extends StatelessWidget {
  const _QrWaitCard({
    required this.payload,
    required this.expiresAt,
    required this.busy,
    required this.onCancel,
    required this.onDevConfirm,
  });

  final String payload;
  final DateTime? expiresAt;
  final bool busy;
  final VoidCallback onCancel;
  final VoidCallback? onDevConfirm;

  @override
  Widget build(BuildContext context) {
    final isFake = payload.startsWith('message-organizer://');
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            '请使用微信扫描二维码，并在微信中确认授权。',
            style: TextStyle(fontSize: 14, color: AppTokens.ink, height: 1.5),
          ),
          const SizedBox(height: 16),
          Center(
            child: Container(
              width: 200,
              height: 200,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppTokens.separator),
              ),
              child: CustomPaint(
                painter: _FakeQrPainter(payload),
              ),
            ),
          ),
          const SizedBox(height: 10),
          Center(
            child: Text(
              isFake
                  ? '本地模拟二维码 · 使用下方调试按钮模拟微信确认'
                  : '二维码内容：${_shorten(payload)}',
              textAlign: TextAlign.center,
              style: AppTokens.caption,
            ),
          ),
          const SizedBox(height: 8),
          Center(
            child: Text(
              _countdownText(expiresAt, expiredLabel: '二维码已过期'),
              style: AppTokens.caption.copyWith(color: AppTokens.amber),
            ),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.center,
            children: [
              TextButton(
                onPressed: busy ? null : onCancel,
                child: const Text('取消'),
              ),
              if (onDevConfirm != null)
                FilledButton(
                  onPressed: busy ? null : onDevConfirm,
                  child: const Text('模拟微信确认'),
                ),
            ],
          ),
        ],
      ),
    );
  }

  String _shorten(String value) {
    if (value.length <= 36) {
      return value;
    }
    return '${value.substring(0, 18)}…${value.substring(value.length - 10)}';
  }
}

/// 待验证卡片：展示测试消息、复制、重新生成与断开。
class _PendingCard extends StatelessWidget {
  const _PendingCard({
    required this.status,
    required this.busy,
    required this.onCopy,
    required this.onRegenerate,
    required this.onDisconnect,
    required this.onDevSend,
  });

  final WechatBindingStatus status;
  final bool busy;
  final VoidCallback onCopy;
  final VoidCallback onRegenerate;
  final VoidCallback onDisconnect;
  final VoidCallback? onDevSend;

  @override
  Widget build(BuildContext context) {
    final overdue = status.verifyDeadline != null &&
        DateTime.now().isAfter(status.verifyDeadline!);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            '向微信 ClawBot 发这条消息，验证它能进入「全部」。',
            style: TextStyle(fontSize: 14, color: AppTokens.ink, height: 1.5),
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
            decoration: BoxDecoration(
              color: AppTokens.nested,
              borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
            ),
            child: Row(
              children: [
                Expanded(
                  child: SelectableText(
                    status.testMessageText ?? '收件测试 1000',
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: AppTokens.accent,
                      letterSpacing: 0.5,
                    ),
                  ),
                ),
                IconButton(
                  tooltip: '复制测试消息',
                  onPressed: onCopy,
                  icon: const Icon(
                    Icons.copy_outlined,
                    size: 18,
                    color: AppTokens.accent,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          Text(
            overdue
                ? '还没有收到测试消息。请确认发送对象是 ClawBot、文本完整，或重新生成测试文本。'
                : _countdownText(
                    status.verifyDeadline,
                    prefix: '验证剩余 ',
                    expiredLabel: '等待已超时',
                  ),
            style: AppTokens.caption.copyWith(
              color: overdue ? AppTokens.danger : AppTokens.secondary,
            ),
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              OutlinedButton(
                onPressed: busy ? null : onRegenerate,
                child: const Text('重新生成测试文本'),
              ),
              TextButton(
                onPressed: busy ? null : onDisconnect,
                child: const Text('断开微信收件'),
              ),
              if (onDevSend != null)
                FilledButton(
                  onPressed: busy ? null : onDevSend,
                  child: const Text('模拟发送测试消息'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// 收件正常卡片：成功提示 + 限流提示 + 断开入口。
class _ActiveCard extends StatelessWidget {
  const _ActiveCard({
    required this.status,
    required this.busy,
    required this.onDisconnect,
  });

  final WechatBindingStatus status;
  final bool busy;
  final VoidCallback onDisconnect;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(
                Icons.check_circle_outline_rounded,
                size: 19,
                color: AppTokens.green,
              ),
              const SizedBox(width: 7),
              const Expanded(
                child: Text(
                  '测试消息已进入「全部」。',
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: AppTokens.ink,
                  ),
                ),
              ),
            ],
          ),
          if (status.isRateLimited) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: AppTokens.amberSoft,
                borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
              ),
              child: Row(
                children: [
                  const Icon(
                    Icons.pause_circle_outline,
                    size: 17,
                    color: AppTokens.amber,
                  ),
                  const SizedBox(width: 7),
                  Expanded(
                    child: Text(
                      '收件暂停，预计 ${_formatClock(status.rateLimitedUntil)} 恢复。',
                      style: AppTokens.caption.copyWith(color: AppTokens.amber),
                    ),
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 14),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed: busy ? null : onDisconnect,
              child: const Text('断开微信收件'),
            ),
          ),
        ],
      ),
    );
  }
}

class _ErrorBanner extends StatelessWidget {
  const _ErrorBanner({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: AppTokens.dangerSoft,
        borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
      ),
      child: Row(
        children: [
          const Icon(Icons.error_outline, size: 17, color: AppTokens.danger),
          const SizedBox(width: 7),
          Expanded(
            child: Text(
              message,
              style: AppTokens.caption.copyWith(color: AppTokens.danger),
            ),
          ),
        ],
      ),
    );
  }
}

/// 把截止时间转换成 mm:ss 倒计时。
String _countdownText(
  DateTime? target, {
  String prefix = '有效期剩余 ',
  required String expiredLabel,
}) {
  if (target == null) {
    return expiredLabel;
  }
  final remaining = target.difference(DateTime.now());
  if (remaining.isNegative) {
    return expiredLabel;
  }
  final minutes = remaining.inMinutes.toString().padLeft(2, '0');
  final seconds = (remaining.inSeconds % 60).toString().padLeft(2, '0');
  return '$prefix$minutes:$seconds';
}

String _formatClock(DateTime? value) {
  if (value == null) {
    return '--:--';
  }
  return '${value.hour.toString().padLeft(2, '0')}:'
      '${value.minute.toString().padLeft(2, '0')}';
}

/// 用确定性图案画一个“二维码外观”的占位图。
///
/// 为什么不用二维码生成库：
/// fake 适配器返回的是本地模拟内容，真实微信扫不出来；
/// 这里只需要一个稳定、像二维码的视觉占位，避免引入额外依赖。
/// 真实适配器上线后，应替换为二维码生成库，把 qr_payload 编码成可扫描图片。
class _FakeQrPainter extends CustomPainter {
  _FakeQrPainter(this.seed);

  final String seed;

  static const _cells = 21;

  @override
  void paint(Canvas canvas, Size size) {
    final background = Paint()..color = Colors.white;
    final foreground = Paint()..color = Colors.black87;
    canvas.drawRect(Offset.zero & size, background);

    final cell = size.width / _cells;
    final hash = seed.codeUnits.fold<int>(17, (value, unit) {
      return (value * 31 + unit) & 0x7fffffff;
    });

    for (var row = 0; row < _cells; row++) {
      for (var column = 0; column < _cells; column++) {
        final finder = _finderValue(row, column);
        final dark = finder ?? (((hash >> ((row * 3 + column) % 29)) & 1) == 1);
        if (!dark) {
          continue;
        }
        canvas.drawRect(
          Rect.fromLTWH(column * cell, row * cell, cell, cell),
          foreground,
        );
      }
    }
  }

  /// 三个角的定位方块。返回 null 表示该格不属于定位图案。
  bool? _finderValue(int row, int column) {
    bool? pattern(int top, int left) {
      if (row < top || row >= top + 7 || column < left || column >= left + 7) {
        return null;
      }
      final r = row - top;
      final c = column - left;
      final border = r == 0 || r == 6 || c == 0 || c == 6;
      final core = r >= 2 && r <= 4 && c >= 2 && c <= 4;
      return border || core;
    }

    return pattern(0, 0) ?? pattern(0, _cells - 7) ?? pattern(_cells - 7, 0);
  }

  @override
  bool shouldRepaint(covariant _FakeQrPainter oldDelegate) {
    return oldDelegate.seed != seed;
  }
}
