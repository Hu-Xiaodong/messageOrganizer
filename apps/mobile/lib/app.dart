import 'package:flutter/material.dart';

import 'core/theme/app_theme.dart';
import 'features/home/home_shell.dart';

/// 应用根组件。
///
/// 这个类只负责三件事：
/// 1. 设置应用标题。
/// 2. 应用全局主题。
/// 3. 指定首页。
class MessageOrganizerApp extends StatelessWidget {
  const MessageOrganizerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '消息整理助手',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: const HomeShell(),
    );
  }
}
