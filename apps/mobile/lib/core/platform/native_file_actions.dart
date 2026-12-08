import 'package:flutter/services.dart';

/// 原生文件操作通道。
///
/// 为什么备份保存需要原生代码：
/// Android 上“让用户选择保存位置”必须弹出系统的文件保存界面
/// （ACTION_CREATE_DOCUMENT），这个界面只能由原生层启动。
/// 纯 Dart 的 file_selector 在 Android 上没有实现“保存到指定位置”。
///
/// 目录迁移与恢复不需要这个通道，它们只在 App 自己的目录里读写。
class NativeFileActions {
  const NativeFileActions._();

  static const MethodChannel _channel =
      MethodChannel('message_organizer/files');

  /// 弹出系统保存界面，把 sourcePath 复制到用户选择的位置。
  ///
  /// 返回 true 表示保存成功，false 表示用户取消。
  /// 原生通道不存在（例如桌面调试）时返回 null，由调用方决定降级方案。
  static Future<bool?> saveAs({
    required String sourcePath,
    required String fileName,
  }) async {
    try {
      final result = await _channel.invokeMethod<bool>('saveAs', {
        'sourcePath': sourcePath,
        'fileName': fileName,
      });
      return result;
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return false;
    }
  }

  /// 获取指定目录的可用空间（字节）。用于迁移前的空间预检。
  static Future<int?> freeSpace(String path) async {
    try {
      return await _channel.invokeMethod<int>('freeSpace', {'path': path});
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }
}
