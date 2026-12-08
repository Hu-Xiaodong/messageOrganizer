import 'dart:io';

import '../../../core/database/library_location.dart';
import '../../../core/platform/native_file_actions.dart';

/// 可选的资料库位置。
class MigrationCandidate {
  const MigrationCandidate({required this.label, required this.path, this.hint});

  final String label;
  final String path;
  final String? hint;
}

/// 目录迁移结果。
class MigrationResult {
  const MigrationResult({required this.targetPath, required this.totalBytes});

  final String targetPath;
  final int totalBytes;
}

class MigrationException implements Exception {
  const MigrationException(this.message);

  final String message;

  @override
  String toString() => message;
}

/// 资料库目录迁移。
///
/// 迁移的核心原则（PRD 2.11）：
/// - 旧目录在切换成功前是唯一可信源；
/// - 新目录复制完成并逐个校验后，才写引导文件切换；
/// - 任何一步失败都保留旧目录，用户可以重试或放弃。
///
/// 为什么不能“删除旧的、复制新的”：
/// 复制过程中断（空间不足、进程被杀）会同时失去新旧两份数据。
class LibraryMigrationService {
  const LibraryMigrationService();

  static const int _minimumFreeBytes = 10 * 1024 * 1024;

  /// 列出可选的资料库位置。
  ///
  /// 只提供两个真实可写的位置：
  /// - App 私有文档目录：最稳，但用户不容易在文件管理器里找到；
  /// - 应用专属外部目录：可以通过数据线或文件管理器找到，仍不需要存储权限。
  ///
  /// 为什么不提供“公共文档目录”：
  /// Android 10 之后 App 默认不能直接写公共目录，需要额外申请高风险权限；
  /// 对本项目来说收益小、风险大，所以不做假选项。
  Future<List<MigrationCandidate>> candidates() async {
    final defaultPath = await LibraryLocation.defaultRootPath();
    final externalPath = await LibraryLocation.externalRootPath();
    return [
      MigrationCandidate(
        label: 'App 默认目录',
        path: defaultPath,
        hint: '最稳定，卸载 App 时会被删除',
      ),
      if (externalPath != null)
        MigrationCandidate(
          label: '应用专属外部目录',
          path: externalPath,
          hint: '可通过文件管理器访问，卸载 App 时会被删除',
        ),
    ];
  }

  /// 计算目标位置可用空间（字节）。原生通道不可用时返回 null。
  Future<int?> freeSpace(String path) {
    return NativeFileActions.freeSpace(path);
  }

  /// 预检：目标可写吗？空间够吗？目标已经有资料库吗？
  Future<void> preflight(String targetPath, {required int sourceBytes}) async {
    if (_samePath(targetPath, LibraryLocation.rootPath)) {
      throw const MigrationException('目标位置与当前资料库相同');
    }

    final target = Directory(targetPath);
    try {
      await target.create(recursive: true);
      final probe = File('${target.path}/.write_probe');
      await probe.writeAsString('ok', flush: true);
      await probe.delete();
    } catch (_) {
      throw const MigrationException('目标位置不可写，请换一个位置');
    }

    final existingDb = File('${target.path}/${LibraryLocation.databaseFileName}');
    if (await existingDb.exists()) {
      throw const MigrationException('目标位置已有资料库，请选择空目录');
    }

    final free = await freeSpace(targetPath);
    if (free != null && free < sourceBytes + _minimumFreeBytes) {
      throw const MigrationException('目标位置空间不足，请清理后重试');
    }
  }

  /// 执行迁移。调用方必须先关闭数据库连接，并在完成后让 Provider 重建连接。
  Future<MigrationResult> migrate(String targetPath) async {
    final sourceRoot = LibraryLocation.rootPath;
    final sourceDb = File('$sourceRoot/${LibraryLocation.databaseFileName}');
    final sourceAttachments =
        Directory('$sourceRoot/${LibraryLocation.attachmentsFolderName}');
    if (!await sourceDb.exists()) {
      throw const MigrationException('当前资料库文件不存在，无法迁移');
    }

    final sourceBytes = await _directorySize(sourceRoot);
    await preflight(targetPath, sourceBytes: sourceBytes);

    final target = Directory(targetPath);
    final tempDb = File('${target.path}/${LibraryLocation.databaseFileName}.migrating');
    final targetAttachments =
        Directory('${target.path}/${LibraryLocation.attachmentsFolderName}');
    final created = <FileSystemEntity>[];

    try {
      // 清理上次失败留下的半成品。
      if (await tempDb.exists()) await tempDb.delete();
      if (await targetAttachments.exists()) {
        await targetAttachments.delete(recursive: true);
      }

      // 1. 复制数据库并校验 SHA-256。
      await sourceDb.copy(tempDb.path);
      created.add(tempDb);
      if (!await _sameContent(sourceDb, tempDb)) {
        throw const MigrationException('数据库复制校验失败，旧资料库未改动');
      }

      // 2. 复制附件目录并逐个校验。
      await targetAttachments.create(recursive: true);
      created.add(targetAttachments);
      if (await sourceAttachments.exists()) {
        await for (final entity in sourceAttachments.list(recursive: true)) {
          final relative = entity.path.substring(sourceAttachments.path.length);
          if (entity is Directory) {
            await Directory('${targetAttachments.path}$relative').create(recursive: true);
          } else if (entity is File) {
            final targetFile = File('${targetAttachments.path}$relative');
            await targetFile.parent.create(recursive: true);
            await entity.copy(targetFile.path);
            created.add(targetFile);
            if (!await _sameContent(entity, targetFile)) {
              throw MigrationException('附件复制校验失败：${entity.path}');
            }
          }
        }
      }

      // 3. 所有文件都校验通过，才把数据库换成正式文件名。
      await tempDb.rename('${target.path}/${LibraryLocation.databaseFileName}');
      created.add(File('${target.path}/${LibraryLocation.databaseFileName}'));

      // 4. 最后一步：原子写引导文件。写完这一刻，才算切换成功。
      await LibraryLocationStore.save(
        LibraryLocationConfig(
          rootPath: target.path,
          libraryId: LibraryLocation.libraryId,
        ),
      );
      LibraryLocation.setRootPath(target.path);

      return MigrationResult(
        targetPath: target.path,
        totalBytes: sourceBytes,
      );
    } catch (error) {
      // 切换失败：清掉新目录里由本次迁移创建的内容，旧目录保持原样。
      for (final entity in created.reversed) {
        try {
          if (await entity.exists()) {
            await entity.delete(recursive: true);
          }
        } catch (_) {
          // 清理失败不应掩盖原始错误。
        }
      }
      try {
        if (await tempDb.exists()) await tempDb.delete();
      } catch (_) {}
      if (error is MigrationException) rethrow;
      throw const MigrationException('迁移失败，旧资料库未改动');
    }
  }

  Future<int> _directorySize(String path) async {
    var total = 0;
    final directory = Directory(path);
    if (!await directory.exists()) return 0;
    await for (final entity in directory.list(recursive: true)) {
      if (entity is File) {
        total += await entity.length();
      }
    }
    return total;
  }

  Future<bool> _sameContent(File a, File b) async {
    final lengthA = await a.length();
    final lengthB = await b.length();
    if (lengthA != lengthB) return false;
    // 逐字节比较数据库和附件，避免“大小一样但内容损坏”。
    // 文件通常不大，流式比较不会一次性占满内存。
    final rafA = await a.open();
    final rafB = await b.open();
    try {
      const chunk = 64 * 1024;
      var offset = 0;
      while (offset < lengthA) {
        final bytesA = await rafA.read(chunk);
        final bytesB = await rafB.read(chunk);
        if (bytesA.length != bytesB.length) return false;
        for (var i = 0; i < bytesA.length; i++) {
          if (bytesA[i] != bytesB[i]) return false;
        }
        offset += bytesA.length;
      }
      return true;
    } finally {
      await rafA.close();
      await rafB.close();
    }
  }

  bool _samePath(String a, String b) {
    String normalize(String value) =>
        value.replaceAll('\\', '/').replaceAll(RegExp(r'/+'), '/').toLowerCase();
    return normalize(a) == normalize(b);
  }
}
