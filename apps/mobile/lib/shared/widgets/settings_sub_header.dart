import 'package:flutter/material.dart';

import '../../core/theme/app_tokens.dart';

/// 设置类子页面的顶部标题区。
///
/// 对照交互原型：所有“设置 → 某个子页”用的都是同一块头部——
/// 左上角一个「‹ 设置」返回入口，下面是 26px 的大标题，
/// 背景是从浅蓝渐变到页面底色（117 度，过渡到 88% 处）。
///
/// 为什么不直接用 AppBar：
/// 原型的头部和页面内容连成一片，没有 AppBar 的边框和阴影，
/// 且返回入口是“‹ 文字”而不是一个返回箭头图标。
/// 自绘这块可以保证三个子页（本地存储、微信收件、登录）视觉完全一致。
class SettingsSubHeader extends StatelessWidget {
  const SettingsSubHeader({
    super.key,
    required this.title,
    required this.backLabel,
    this.onBack,
  });

  /// 大标题，例如「本地存储」。
  final String title;

  /// 返回入口文字，例如「设置」「消息」。
  final String backLabel;

  /// 点击返回。不传则退回系统上一页。
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    return Container(
      padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 14),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppTokens.headerWash, AppTokens.paper],
          stops: [0, 0.88],
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          InkWell(
            onTap: onBack ?? () => Navigator.of(context).maybePop(),
            borderRadius: BorderRadius.circular(AppTokens.radiusControl),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 2),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(
                    Icons.chevron_left_rounded,
                    size: 18,
                    color: AppTokens.accent,
                  ),
                  Text(
                    backLabel,
                    style: AppTokens.button.copyWith(color: AppTokens.accent),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 4),
          Padding(
            padding: const EdgeInsets.only(left: 2),
            child: Text(title, style: AppTokens.pageTitle),
          ),
        ],
      ),
    );
  }
}
