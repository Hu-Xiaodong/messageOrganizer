import 'package:flutter/material.dart';

import 'app_tokens.dart';

/// 全局主题。
///
/// 为什么统一放在这里：
/// - 颜色、圆角、卡片样式只维护一份，页面里不写死具体色值。
/// - 后续换品牌色或做深色模式，只改这个文件和 app_tokens.dart。
///
/// 这里不再用 ColorScheme.fromSeed 让 Material 自行推导色板，
/// 而是直接把原型色板写进 ColorScheme：由种子色推导出来的容器色、次级文字色
/// 会与原型有偏差，导致同样的卡片在两端看起来颜色不同。
class AppTheme {
  const AppTheme._();

  static ThemeData light() {
    const colorScheme = ColorScheme.light(
      primary: AppTokens.accent,
      onPrimary: AppTokens.onAccent,
      primaryContainer: AppTokens.accentSoft,
      onPrimaryContainer: AppTokens.accent,
      secondary: AppTokens.secondary,
      onSecondary: AppTokens.onAccent,
      surface: AppTokens.surface,
      onSurface: AppTokens.ink,
      onSurfaceVariant: AppTokens.secondary,
      error: AppTokens.danger,
      onError: AppTokens.onAccent,
      outline: AppTokens.separator,
      outlineVariant: AppTokens.separator,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: AppTokens.paper,
      // 全局字体族与行高：原型 14px/1.5，中文优先用系统黑体。
      fontFamilyFallback: const ['PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei'],
      textTheme: const TextTheme(
        bodyMedium: TextStyle(color: AppTokens.ink, fontSize: 14, height: 1.5),
        bodySmall: TextStyle(color: AppTokens.secondary, fontSize: 12, height: 1.45),
      ),
      // 原型顶部标题区不是纯白 AppBar，而是浅蓝渐变；由页面自己画 Header，
      // 这里只保证不出现 Material 默认的白色描边和阴影。
      appBarTheme: const AppBarTheme(
        backgroundColor: AppTokens.surface,
        surfaceTintColor: Colors.transparent,
        foregroundColor: AppTokens.ink,
        elevation: 0,
        centerTitle: false,
        titleTextStyle: TextStyle(
          color: AppTokens.ink,
          fontSize: 17,
          fontWeight: FontWeight.w600,
        ),
      ),
      cardTheme: CardThemeData(
        margin: EdgeInsets.zero,
        elevation: 0,
        color: AppTokens.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusCard),
        ),
      ),
      // 底部导航改成“无指示器、选中项浅蓝底”的样式，见 home_shell 的自绘导航。
      navigationBarTheme: const NavigationBarThemeData(
        backgroundColor: AppTokens.surface,
        indicatorColor: Colors.transparent,
        elevation: 0,
        height: 62,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: AppTokens.accent,
          foregroundColor: AppTokens.onAccent,
          textStyle: AppTokens.button,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppTokens.accent,
          side: const BorderSide(color: AppTokens.separator),
          textStyle: AppTokens.button,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          ),
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: AppTokens.separator,
        thickness: 1,
        space: 1,
      ),
      snackBarTheme: const SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: AppTokens.ink,
      ),
    );
  }
}
