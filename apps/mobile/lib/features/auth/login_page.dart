import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import 'auth_api.dart';
import 'auth_controller.dart';
import 'captcha_dialog.dart';

/// 登录页：邮箱验证码 + 滑块校验。
///
/// 流程（与 PRD 2.12 一致）：
/// 1. 输入邮箱、勾选协议。
/// 2. 点“获取验证码”弹出滑块，拖动对齐后服务端发凭证。
/// 3. 用凭证换取邮件验证码，按钮进入 60 秒倒计时。
/// 4. 输入 6 位验证码登录；首次登录服务端自动创建账号。
///
/// 未登录也能使用 App 的本机功能，所以登录页是“可选入口”，不是启动拦截页。
class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});

  @override
  ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> {
  static final _emailPattern =
      RegExp(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$');

  final _emailController = TextEditingController();
  final _codeController = TextEditingController();

  bool _agreed = false;
  bool _sending = false;
  bool _loggingIn = false;
  int _cooldown = 0;
  Timer? _cooldownTimer;

  @override
  void dispose() {
    _cooldownTimer?.cancel();
    _emailController.dispose();
    _codeController.dispose();
    super.dispose();
  }

  void _showMessage(String text) {
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  void _startCooldown(int seconds) {
    _cooldownTimer?.cancel();
    setState(() => _cooldown = seconds);
    _cooldownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      setState(() => _cooldown -= 1);
      if (_cooldown <= 0) {
        timer.cancel();
      }
    });
  }

  Future<void> _requestCode() async {
    final email = _emailController.text.trim();
    if (!_emailPattern.hasMatch(email)) {
      _showMessage('请输入有效的邮箱地址');
      return;
    }
    if (!_agreed) {
      _showMessage('请先阅读并同意用户协议');
      return;
    }

    setState(() => _sending = true);
    try {
      final api = ref.read(authApiProvider);
      final challenge = await api.issueCaptcha(email: email);
      if (!mounted) {
        return;
      }

      final verifiedToken = await showDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (dialogContext) => CaptchaDialog(
          api: api,
          challenge: challenge,
          email: email,
        ),
      );
      if (verifiedToken == null) {
        return;
      }

      final result = await api.sendCode(
        email: email,
        captchaToken: verifiedToken,
        requestId: generateRequestId(),
      );
      if (!mounted) {
        return;
      }
      _startCooldown(result.cooldownSeconds);
      _showMessage('验证码已发送至 ${result.maskedEmail}，10 分钟内有效');
    } on ApiException catch (error) {
      if (!mounted) {
        return;
      }
      if (error.code == 'CODE_COOLDOWN') {
        final retryAfter = error.details['retry_after_seconds'];
        if (retryAfter is int) {
          _startCooldown(retryAfter);
        }
      }
      _showMessage(error.message);
    } finally {
      if (mounted) {
        setState(() => _sending = false);
      }
    }
  }

  Future<void> _login() async {
    final email = _emailController.text.trim();
    final code = _codeController.text.trim();
    if (!_emailPattern.hasMatch(email)) {
      _showMessage('请输入有效的邮箱地址');
      return;
    }
    if (code.length != 6) {
      _showMessage('请输入 6 位验证码');
      return;
    }
    // 自动注册同样要求先同意协议：新用户第一次登录就会创建账号，
    // 没有同意协议就建号是不合规的，所以登录前也检查一次。
    if (!_agreed) {
      _showMessage('请先阅读并同意用户协议');
      return;
    }

    setState(() => _loggingIn = true);
    try {
      final result = await ref.read(authControllerProvider.notifier).login(
            email: email,
            code: code,
          );
      if (!mounted) {
        return;
      }
      if (result.isNewUser) {
        // 新用户：用弹窗明确告诉用户“账号已自动创建”，而不是一闪而过的提示。
        // 为什么不用 SnackBar：
        // 这一步同时完成了注册，用户需要清楚知道自己的账号是什么，
        // 以及以后换手机如何找回。SnackBar 会自动消失，容易错过。
        await _showWelcomeDialog(email);
      } else {
        _showMessage('登录成功');
      }
      if (mounted) {
        Navigator.of(context).pop(true);
      }
    } on ApiException catch (error) {
      _showMessage(error.message);
    } finally {
      if (mounted) {
        setState(() => _loggingIn = false);
      }
    }
  }

  /// 首次登录自动注册成功后的欢迎弹窗。
  ///
  /// 内容说明三件事：
  /// 1. 账号已经自动创建（用户邮箱就是账号）；
  /// 2. 以后在别的设备用同一个邮箱登录，就能看到云端消息；
  /// 3. 本机已经写过的内容不会因为登录而丢失。
  Future<void> _showWelcomeDialog(String email) async {
    if (!mounted) {
      return;
    }
    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => AlertDialog(
        icon: const Icon(Icons.person_add_alt_1_rounded),
        title: const Text('账号已创建'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('未找到该邮箱的账号，已为你自动注册：\n$email'),
            const SizedBox(height: 10),
            const Text('以后在其它设备用同一邮箱登录，即可看到云端消息。'),
            const SizedBox(height: 6),
            const Text('本机已记录的内容不会因为登录而丢失。'),
          ],
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('开始使用'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final canSend = !_sending && !_loggingIn && _cooldown == 0;

    return Scaffold(
      appBar: AppBar(title: const Text('登录')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 40),
          children: [
            Icon(
              Icons.mark_email_read_outlined,
              size: 56,
              color: theme.colorScheme.primary,
            ),
            const SizedBox(height: 12),
            Text(
              '登录后可绑定微信收件与跨设备恢复',
              textAlign: TextAlign.center,
              style: theme.textTheme.titleMedium,
            ),
            const SizedBox(height: 4),
            Text(
              '不登录也可以使用本机功能',
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 28),
            TextField(
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(
                labelText: '邮箱',
                hintText: 'lin@example.com',
                prefixIcon: Icon(Icons.mail_outline),
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Checkbox(
                  value: _agreed,
                  onChanged: (value) {
                    setState(() => _agreed = value ?? false);
                  },
                ),
                Expanded(
                  child: Text(
                    '我已阅读并同意《用户协议》与《隐私政策》',
                    style: theme.textTheme.bodySmall,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '首次使用无需注册，验证后会自动创建账号。',
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: canSend ? _requestCode : null,
              icon: const Icon(Icons.shield_outlined),
              label: Text(
                _sending
                    ? '处理中...'
                    : _cooldown > 0
                        ? '$_cooldown 秒后重发'
                        : '获取验证码',
              ),
            ),
            const SizedBox(height: 20),
            TextField(
              controller: _codeController,
              keyboardType: TextInputType.number,
              maxLength: 6,
              decoration: const InputDecoration(
                labelText: '验证码',
                hintText: '6 位数字',
                prefixIcon: Icon(Icons.password),
                border: OutlineInputBorder(),
                counterText: '',
              ),
              onChanged: (value) {
                // 只保留数字，粘贴超长内容时截取前 6 位（PRD E-L05）。
                final digits = value.replaceAll(RegExp(r'[^0-9]'), '');
                final trimmed =
                    digits.length > 6 ? digits.substring(0, 6) : digits;
                if (trimmed != value) {
                  _codeController.value = TextEditingValue(
                    text: trimmed,
                    selection: TextSelection.collapsed(offset: trimmed.length),
                  );
                }
              },
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: _loggingIn ? null : _login,
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Text(_loggingIn ? '登录中...' : '登录'),
              ),
            ),
            const SizedBox(height: 24),
            Text(
              '验证码 10 分钟内有效，只能使用一次。'
              '没收到请检查垃圾箱，60 秒后可重新获取。',
              textAlign: TextAlign.center,
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
