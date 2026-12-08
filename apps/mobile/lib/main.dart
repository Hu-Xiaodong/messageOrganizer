import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app.dart';
import 'core/database/library_location.dart';

/// 应用入口。
///
/// WidgetsFlutterBinding.ensureInitialized() 的作用：
/// 在 runApp 之前初始化 Flutter 与原生平台的通信通道。
/// M1 起登录令牌要读写系统安全存储，必须提前初始化通道。
///
/// ProviderScope 是 Riverpod 的“容器”：
/// 它保存全局状态（例如当前登录用户），所有页面都从这里读取同一份数据。
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // 先读“资料库放在哪”的引导文件，再启动界面。
  // 数据库对象是同步创建的，如果这里不先初始化，它不知道去哪个目录打开文件。
  await LibraryLocationStore.initialize();
  runApp(const ProviderScope(child: MessageOrganizerApp()));
}
