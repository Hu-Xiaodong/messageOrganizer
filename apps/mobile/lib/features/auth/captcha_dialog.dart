import 'dart:convert';

import 'package:flutter/material.dart';

import '../../core/network/api_client.dart';
import 'auth_api.dart';
import 'auth_models.dart';

/// 滑块验证弹窗。
///
/// 服务端返回一张 320×160 的图片，缺口位置是随机的。
/// 用户拖动半透明方块对准缺口，松手后把横坐标发给服务端校验。
///
/// 注意：这里传给服务端的 offsetX 是“图片原始像素坐标”，
/// 不是屏幕坐标。屏幕宽度不同，需要按比例换算，否则小屏手机永远对不准。
class CaptchaDialog extends StatefulWidget {
  const CaptchaDialog({
    super.key,
    required this.api,
    required this.challenge,
    this.email,
  });

  final AuthApi api;
  final CaptchaChallenge challenge;
  final String? email;

  @override
  State<CaptchaDialog> createState() => _CaptchaDialogState();
}

class _CaptchaDialogState extends State<CaptchaDialog> {
  late CaptchaChallenge _challenge = widget.challenge;
  double _offsetX = 0;
  bool _verifying = false;
  bool _refreshing = false;
  String? _error;

  Future<void> _submit() async {
    if (_verifying) {
      return;
    }
    setState(() {
      _verifying = true;
      _error = null;
    });

    try {
      final passed = await widget.api.verifyCaptcha(
        token: _challenge.token,
        offsetX: _offsetX.round(),
        email: widget.email,
      );
      if (!mounted) {
        return;
      }
      if (passed) {
        // 把“已验证通过”的凭证交给登录页，由它去发验证码。
        Navigator.of(context).pop(_challenge.token);
      } else {
        setState(() => _error = '验证未通过，请重试');
      }
    } on ApiException catch (error) {
      if (!mounted) {
        return;
      }
      setState(() => _error = error.message);
      // 凭证过期或答案错误时，换一张图让用户重试（PRD：失败后刷新拼图）。
      if (error.code == 'CAPTCHA_FAILED' || error.code == 'CAPTCHA_EXPIRED') {
        await _refresh();
      }
    } finally {
      if (mounted) {
        setState(() => _verifying = false);
      }
    }
  }

  Future<void> _refresh() async {
    if (_refreshing) {
      return;
    }
    setState(() => _refreshing = true);
    try {
      final challenge = await widget.api.issueCaptcha(email: widget.email);
      if (!mounted) {
        return;
      }
      setState(() {
        _challenge = challenge;
        _offsetX = 0;
        _error = null;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    } finally {
      if (mounted) {
        setState(() => _refreshing = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final imageBytes = base64Decode(_challenge.image.split(',').last);

    return AlertDialog(
      title: const Text('安全验证'),
      content: SizedBox(
        width: double.maxFinite,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              '拖动下方的方块，让它在图片缺口处对齐',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            LayoutBuilder(
              builder: (context, constraints) {
                final displayWidth = constraints.maxWidth;
                final scale = displayWidth / _challenge.width;
                final displayHeight = _challenge.height * scale;
                final pieceSize = _challenge.pieceSize * scale;
                final pieceTop = _challenge.pieceTop * scale;
                final maxOffset = _challenge.width - _challenge.pieceSize;

                return ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: SizedBox(
                    width: displayWidth,
                    height: displayHeight,
                    child: Stack(
                      children: [
                        Positioned.fill(
                          child: Image.memory(
                            imageBytes,
                            fit: BoxFit.fill,
                            gaplessPlayback: true,
                          ),
                        ),
                        Positioned(
                          left: _offsetX * scale,
                          top: pieceTop,
                          width: pieceSize,
                          height: pieceSize,
                          child: GestureDetector(
                            onHorizontalDragUpdate: (details) {
                              setState(() {
                                _offsetX = (_offsetX + details.delta.dx / scale)
                                    .clamp(0.0, maxOffset)
                                    .toDouble();
                              });
                            },
                            onHorizontalDragEnd: (_) => _submit(),
                            child: Container(
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.55),
                                border: Border.all(
                                  color: Theme.of(context).colorScheme.primary,
                                  width: 2,
                                ),
                                borderRadius: BorderRadius.circular(6),
                              ),
                              child: Icon(
                                Icons.drag_indicator,
                                color: Theme.of(context).colorScheme.primary,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: Text(
                    _error ?? (_verifying ? '正在校验...' : '松手即校验'),
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: _error == null
                              ? Theme.of(context).colorScheme.onSurfaceVariant
                              : Theme.of(context).colorScheme.error,
                        ),
                  ),
                ),
                TextButton(
                  onPressed: _refreshing ? null : _refresh,
                  child: Text(_refreshing ? '加载中...' : '换一张'),
                ),
              ],
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _verifying ? null : () => Navigator.of(context).pop(),
          child: const Text('取消'),
        ),
      ],
    );
  }
}
