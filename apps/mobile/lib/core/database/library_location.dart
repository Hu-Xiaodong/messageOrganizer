import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:uuid/uuid.dart';

/// 资料库位置配置。
///
/// 为什么把“资料库放在哪”单独存一个引导文件，而不是只存数据库里：
/// 数据库本身就在资料库里。如果位置只记在数据库里，App 启动时根本不知道去
/// 哪个目录打开数据库，形成“先有鸡还是先有蛋”的问题。
///
/// 引导文件很小，放在 App 支持目录（getApplicationSupportDirectory）：
/// - 它不随资料库迁移而移动，永远指向“当前资料库”；
/// - 卸载 App 时系统会一起删除，不会残留指向已删除目录的配置。
class LibraryLocationConfig {
  const LibraryLocationConfig({
    required this.rootPath,
    required this.libraryId,
  });

  /// 资料库根目录的绝对路径，例如 /data/user/0/<包名>/app_flutter/message_organizer。
  final String rootPath;

  /// 资料库唯一标识。备份 manifest 用它区分“同一个库的不同备份”。
  final String libraryId;

  Map<String, dynamic> toJson() => {
        'root_path': rootPath,
        'library_id': libraryId,
      };

  factory LibraryLocationConfig.fromJson(Map<String, dynamic> json) {
    return LibraryLocationConfig(
      rootPath: json['root_path'] as String,
      libraryId: json['library_id'] as String,
    );
  }
}

/// 全局资料库位置。
///
/// 为什么用静态变量而不是依赖注入：
/// Drift 的数据库对象在 Provider 创建时同步构造，而“读引导文件”是异步操作。
/// App 启动时先把配置读出来写进这里，之后数据库就可以同步拿到路径。
/// 迁移目录时也先更新这里，再让 Provider 重建数据库连接。
class LibraryLocation {
  const LibraryLocation._();

  static const String defaultFolderName = 'message_organizer';
  static const String databaseFileName = 'library.db';
  static const String attachmentsFolderName = 'attachments';
  static const String backupFolderName = 'backups';

  static String? _rootPath;
  static String _libraryId = '';

  static String get rootPath {
    final value = _rootPath;
    if (value == null) {
      throw StateError('资料库位置尚未初始化，请先调用 LibraryLocationStore.initialize');
    }
    return value;
  }

  static String get libraryId => _libraryId;

  static String get databasePath => '$rootPath/$databaseFileName';
  static String get attachmentsPath => '$rootPath/$attachmentsFolderName';
  static String get backupsPath => '$rootPath/$backupFolderName';

  /// App 默认资料库目录。安卓上是 App 私有文档目录，卸载 App 会一起删除。
  static Future<String> defaultRootPath() async {
    final documents = await getApplicationDocumentsDirectory();
    return '${documents.path}/$defaultFolderName';
  }

  /// 应用专属外部目录。安卓上是
  /// /storage/emulated/0/Android/data/<包名>/files/message_organizer。
  ///
  /// 它比公共目录更适合当“可切换的资料库”：
  /// Android 10 之后 App 不能随意写公共目录，但应用专属外部目录始终可写；
  /// 用户又可以通过文件管理器找到它，方便拷贝到电脑。
  static Future<String?> externalRootPath() async {
    final directory = await getExternalStorageDirectory();
    if (directory == null) return null;
    return '${directory.path}/$defaultFolderName';
  }

  static void apply(LibraryLocationConfig config) {
    _rootPath = config.rootPath;
    _libraryId = config.libraryId;
  }

  /// 仅在迁移成功后使用：保留原 library_id，只换根目录。
  static void setRootPath(String path) {
    _rootPath = path;
  }
}

/// 引导文件的读写。
class LibraryLocationStore {
  const LibraryLocationStore._();

  static const String _fileName = 'library_location.json';
  static const Uuid _uuid = Uuid();

  static Future<File> configFile() async {
    final support = await getApplicationSupportDirectory();
    await support.create(recursive: true);
    return File('${support.path}/$_fileName');
  }

  /// 启动时调用：读取引导文件；不存在或损坏时创建默认配置。
  static Future<LibraryLocationConfig> initialize() async {
    final config = await _read();
    if (config != null) {
      final directory = Directory(config.rootPath);
      try {
        if (!directory.existsSync()) {
          await directory.create(recursive: true);
        }
        LibraryLocation.apply(config);
        return config;
      } catch (_) {
        // 配置指向的目录不可用（例如外部存储被拔出），
        // 不覆盖原配置，回退到默认目录，保证 App 仍能启动。
        final fallback = await _createDefault();
        LibraryLocation.apply(fallback);
        return fallback;
      }
    }

    final created = await _createDefault();
    await save(created);
    LibraryLocation.apply(created);
    return created;
  }

  static Future<LibraryLocationConfig?> _read() async {
    try {
      final file = await configFile();
      if (!await file.exists()) return null;
      final decoded = jsonDecode(await file.readAsString());
      if (decoded is! Map<String, dynamic>) return null;
      final root = decoded['root_path'];
      final libraryId = decoded['library_id'];
      if (root is! String || root.isEmpty) return null;
      if (libraryId is! String || libraryId.isEmpty) return null;
      return LibraryLocationConfig(rootPath: root, libraryId: libraryId);
    } catch (_) {
      // 引导文件损坏时按“没有配置”处理，不能因此让 App 打不开。
      return null;
    }
  }

  static Future<LibraryLocationConfig> _createDefault() async {
    final root = await LibraryLocation.defaultRootPath();
    await Directory(root).create(recursive: true);
    return LibraryLocationConfig(rootPath: root, libraryId: _uuid.v4());
  }

  /// 原子写引导文件：先写临时文件，再替换正式文件。
  ///
  /// 直接覆盖原文件时，如果写到一半断电，会留下半个 JSON，
  /// 下次启动就解析失败、找不到资料库。先写临时文件再改名，
  /// 操作系统保证“改名”要么完成要么没发生。
  static Future<void> save(LibraryLocationConfig config) async {
    final file = await configFile();
    final temp = File('${file.path}.tmp');
    await temp.writeAsString(jsonEncode(config.toJson()), flush: true);
    if (await file.exists()) {
      await file.delete();
    }
    await temp.rename(file.path);
  }
}
