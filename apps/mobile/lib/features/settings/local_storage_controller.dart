import 'dart:io';

import 'package:drift/drift.dart' show Value;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../core/database/app_database.dart';
import '../../core/database/library_location.dart';
import '../../core/platform/native_file_actions.dart';
import '../library/data/backup_service.dart';
import '../library/data/library_migration_service.dart';
import '../library/data/restore_service.dart';
import '../library/library_providers.dart';

/// 备份、恢复、迁移的执行状态。
class StorageActionState {
  const StorageActionState({
    this.isBusy = false,
    this.message,
    this.error,
  });

  final bool isBusy;
  final String? message;
  final String? error;
}

final backupServiceProvider = Provider<BackupService>(
  (ref) => BackupService(
    ref.watch(databaseProvider),
    ref.watch(messageRepositoryProvider),
  ),
);

final restoreServiceProvider = Provider<RestoreService>(
  (ref) => const RestoreService(),
);

final migrationServiceProvider = Provider<LibraryMigrationService>(
  (ref) => const LibraryMigrationService(),
);

final localStorageControllerProvider =
    NotifierProvider<LocalStorageController, StorageActionState>(
  LocalStorageController.new,
);

/// 本地存储页的动作编排。
///
/// 为什么把“关数据库、换文件、让 Provider 重建”放在控制器里：
/// 页面只应该关心“用户点了什么、结果显示什么”；
/// 数据库连接的生命周期属于基础设施，不能散落在 UI 代码里。
class LocalStorageController extends Notifier<StorageActionState> {
  static const _uuid = Uuid();

  @override
  StorageActionState build() => const StorageActionState();

  /// 备份并让用户选择保存位置。
  Future<BackupResult?> backup() async {
    if (state.isBusy) return null;
    state = const StorageActionState(isBusy: true);

    final repository = ref.read(messageRepositoryProvider);
    try {
      final result = await ref
          .read(backupServiceProvider)
          .createBackup(appVersion: '0.1.0');

      // 系统保存界面只能由原生层弹出；返回 null 表示当前平台没有该通道。
      final saved = await NativeFileActions.saveAs(
        sourcePath: result.filePath,
        fileName: result.fileName,
      );

      if (saved == false) {
        // 用户取消保存：App 内部副本仍在，记一条记录并提示位置。
        await _recordBackup(result, filePath: result.filePath);
        state = StorageActionState(
          message: '已取消保存，备份副本保留在资料库 backups 目录',
        );
        return result;
      }

      await _recordBackup(result, filePath: result.filePath);
      await repository.setLastBackupAt(DateTime.now());
      ref.invalidate(lastBackupAtProvider);
      ref.invalidate(libraryStatsProvider);
      state = StorageActionState(
        message: saved == null
            ? '备份完成：${result.filePath}'
            : '备份完成，已保存到你选择的位置',
      );
      return result;
    } catch (error) {
      await _recordBackupFailure(_messageOf(error));
      state = StorageActionState(error: _messageOf(error));
      return null;
    }
  }

  Future<void> _recordBackup(BackupResult result, {String? filePath}) async {
    final repository = ref.read(messageRepositoryProvider);
    await repository.insertBackupRecord(
      BackupRecordsCompanion.insert(
        backupId: _uuid.v4(),
        fileName: result.fileName,
        filePath: Value(filePath),
        createdAt: DateTime.now().toUtc().toIso8601String(),
        messageCount: result.messageCount,
        attachmentCount: result.attachmentCount,
        totalSizeBytes: result.totalSizeBytes,
        manifestVersion: BackupManifest.currentFormatVersion,
        schemaVersion: ref.read(databaseProvider).schemaVersion,
        result: 'success',
      ),
    );
  }

  Future<void> _recordBackupFailure(String reason) async {
    try {
      final repository = ref.read(messageRepositoryProvider);
      await repository.insertBackupRecord(
        BackupRecordsCompanion.insert(
          backupId: _uuid.v4(),
          fileName: '',
          filePath: const Value(null),
          createdAt: DateTime.now().toUtc().toIso8601String(),
          messageCount: 0,
          attachmentCount: 0,
          totalSizeBytes: 0,
          manifestVersion: BackupManifest.currentFormatVersion,
          schemaVersion: ref.read(databaseProvider).schemaVersion,
          result: 'failed',
          failReason: Value(reason),
        ),
      );
    } catch (_) {
      // 连记录都写不进去时只能放弃，不能覆盖原始错误提示。
    }
  }

  /// 恢复备份。
  ///
  /// mode 为 null 表示目标库为空；否则必须是 merge 或 overwrite。
  Future<void> restore({
    required BackupBundle bundle,
    String? mode,
    String? pickedPath,
  }) async {
    if (state.isBusy) return;
    state = const StorageActionState(isBusy: true);

    final repository = ref.read(messageRepositoryProvider);
    final db = ref.read(databaseProvider);
    final targetRoot = LibraryLocation.rootPath;

    try {
      if (mode == 'overwrite') {
        await repository.checkpoint();
        await db.close();
        try {
          await ref.read(restoreServiceProvider).overwrite(bundle);
        } catch (_) {
          // 覆盖失败时旧库可能被改了名字，让 Provider 重开现有资料库。
          ref.invalidate(databaseProvider);
          rethrow;
        }
        ref.invalidate(databaseProvider);
        // 等新数据库连接建立后，把恢复记录写进“恢复后的库”。
        await _recordRestore(
          sourcePath: pickedPath ?? bundle.sourcePath,
          targetRoot: targetRoot,
          mode: mode,
          result: 'success',
        );
      } else {
        await ref.read(restoreServiceProvider).merge(db, bundle);
        await _recordRestore(
          sourcePath: pickedPath ?? bundle.sourcePath,
          targetRoot: targetRoot,
          mode: mode,
          result: 'success',
        );
      }

      ref.invalidate(libraryStatsProvider);
      state = StorageActionState(
        message: mode == 'overwrite'
            ? '恢复完成，资料库已整库替换'
            : mode == 'merge'
                ? '恢复完成，备份数据已合并'
                : '恢复完成，备份数据已写入当前资料库',
      );
    } catch (error) {
      await _recordRestore(
        sourcePath: pickedPath ?? bundle.sourcePath,
        targetRoot: targetRoot,
        mode: mode,
        result: 'failed',
        failReason: _messageOf(error),
      );
      state = StorageActionState(error: _messageOf(error));
    }
  }

  Future<void> _recordRestore({
    required String sourcePath,
    required String targetRoot,
    required String? mode,
    required String result,
    String? failReason,
  }) async {
    try {
      final repository = ref.read(messageRepositoryProvider);
      await repository.insertRestoreRecord(
        RestoreRecordsCompanion.insert(
          restoreId: _uuid.v4(),
          backupId: const Value(null),
          sourcePath: sourcePath,
          targetRoot: targetRoot,
          conflictMode: Value(mode),
          restoredAt: DateTime.now().toUtc().toIso8601String(),
          result: result,
          failReason: Value(failReason),
        ),
      );
    } catch (_) {
      // 记录失败不能影响“恢复本身已经成功”的事实。
    }
  }

  /// 迁移资料库目录。
  Future<MigrationResult?> migrateTo(String targetPath) async {
    if (state.isBusy) return null;
    state = const StorageActionState(isBusy: true);

    final repository = ref.read(messageRepositoryProvider);
    final db = ref.read(databaseProvider);
    try {
      await repository.checkpoint();
      await db.close();
      final result = await ref
          .read(migrationServiceProvider)
          .migrate(targetPath);
      // 迁移成功：让所有依赖数据库的 Provider 用新目录重新连接。
      ref.invalidate(databaseProvider);
      ref.invalidate(libraryStatsProvider);
      state = StorageActionState(message: '已切换到 ${result.targetPath}');
      return result;
    } catch (error) {
      // 失败时旧目录没变，重新打开旧库，用户仍可继续使用。
      ref.invalidate(databaseProvider);
      state = StorageActionState(error: _messageOf(error));
      return null;
    }
  }

  /// 清空提示（页面消费完 SnackBar 后调用）。
  void clearFeedback() {
    state = const StorageActionState();
  }

  String _messageOf(Object error) {
    if (error is BackupException) return error.message;
    if (error is MigrationException) return error.message;
    if (error is FileSystemException) return '文件操作失败：${error.message}';
    return '操作失败，请稍后重试';
  }
}
