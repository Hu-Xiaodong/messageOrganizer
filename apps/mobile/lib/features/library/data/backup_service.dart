import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:crypto/crypto.dart';
import 'package:uuid/uuid.dart';

import '../../../core/database/app_database.dart';
import '../../../core/database/library_location.dart';
import 'message_repository.dart';

/// 备份 manifest（清单）。
///
/// 备份文件 .mobak 本质是 ZIP，里面必须有一份 manifest.json，
/// 告诉恢复程序：这个备份是什么格式、包含多少数据、每个文件的 SHA-256。
/// 没有清单就只能“猜”，恢复时无法判断文件是否完整。
class BackupManifest {
  const BackupManifest({
    required this.formatVersion,
    required this.schemaVersion,
    required this.libraryId,
    required this.createdAt,
    required this.appVersion,
    required this.messageCount,
    required this.attachmentCount,
    required this.totalSizeBytes,
    required this.checksums,
  });

  static const int currentFormatVersion = 1;

  final int formatVersion;
  final int schemaVersion;
  final String libraryId;
  final String createdAt;
  final String appVersion;
  final int messageCount;
  final int attachmentCount;
  final int totalSizeBytes;

  /// 相对路径 → SHA-256。例如 "library.db"、"attachments/xxx.pdf"。
  final Map<String, String> checksums;

  Map<String, dynamic> toJson() => {
        'format_version': formatVersion,
        'schema_version': schemaVersion,
        'library_id': libraryId,
        'created_at': createdAt,
        'app_version': appVersion,
        'message_count': messageCount,
        'attachment_count': attachmentCount,
        'total_size_bytes': totalSizeBytes,
        'checksums': checksums,
      };

  factory BackupManifest.fromJson(Map<String, dynamic> json) {
    final rawChecksums = json['checksums'];
    return BackupManifest(
      formatVersion: json['format_version'] as int,
      schemaVersion: json['schema_version'] as int,
      libraryId: json['library_id'] as String,
      createdAt: json['created_at'] as String,
      appVersion: json['app_version'] as String? ?? '',
      messageCount: json['message_count'] as int? ?? 0,
      attachmentCount: json['attachment_count'] as int? ?? 0,
      totalSizeBytes: json['total_size_bytes'] as int? ?? 0,
      checksums: rawChecksums is Map<String, dynamic>
          ? rawChecksums.map((key, value) => MapEntry(key, value as String))
          : const {},
    );
  }
}

/// 备份生成结果。
class BackupResult {
  const BackupResult({
    required this.filePath,
    required this.fileName,
    required this.messageCount,
    required this.attachmentCount,
    required this.totalSizeBytes,
  });

  /// App 内部先生成的备份文件路径。用户取消保存时，文件仍留在这里。
  final String filePath;
  final String fileName;
  final int messageCount;
  final int attachmentCount;
  final int totalSizeBytes;
}

class BackupException implements Exception {
  const BackupException(this.message);

  final String message;

  @override
  String toString() => message;
}

/// 备份生成器。
///
/// 关键点：
/// 1. 数据库用 VACUUM INTO 生成一致性快照，避免复制到写了一半的 WAL；
/// 2. 附件只收录“已经保存到本机”的文件，云端没下载的无法备份；
/// 3. 每个文件都算 SHA-256 写进 manifest，恢复时逐个校验。
class BackupService {
  BackupService(this._db, this._repository);

  final AppDatabase _db;
  final MessageRepository _repository;

  Future<BackupResult> createBackup({required String appVersion}) async {
    final libraryId =
        await _repository.ensureLibraryId(LibraryLocation.libraryId);
    final now = DateTime.now();
    final stamp = _timestamp(now);
    final fileName = 'message-organizer-$stamp.mobak';

    final staging = Directory('${LibraryLocation.backupsPath}/staging');
    if (await staging.exists()) {
      await staging.delete(recursive: true);
    }
    await staging.create(recursive: true);

    try {
      final databaseFile = File('${staging.path}/library.db');
      await _snapshotDatabase(databaseFile);
      final databaseBytes = await databaseFile.readAsBytes();

      final checksums = <String, String>{
        'library.db': sha256.convert(databaseBytes).toString(),
      };
      var attachmentCount = 0;
      var totalSize = databaseBytes.length;
      final archive = Archive();

      for (final attachment in await _repository.allAttachments()) {
        if (attachment.localPath.isEmpty) continue;
        final source = File(attachment.localPath);
        if (!await source.exists()) continue;

        // 备份包内统一使用“附件 ID_文件名”，避免同名文件互相覆盖。
        final safeName = _safeFileName(attachment.fileName);
        final relative = 'attachments/${attachment.attachmentId}_$safeName';
        final bytes = await source.readAsBytes();
        final checksum = sha256.convert(bytes).toString();
        checksums[relative] = checksum;
        totalSize += bytes.length;
        attachmentCount++;
        archive.addFile(ArchiveFile(relative, bytes.length, bytes));
      }

      final manifest = BackupManifest(
        formatVersion: BackupManifest.currentFormatVersion,
        schemaVersion: _db.schemaVersion,
        libraryId: libraryId,
        createdAt: now.toUtc().toIso8601String(),
        appVersion: appVersion,
        messageCount: await _repository.countMessages(),
        attachmentCount: attachmentCount,
        totalSizeBytes: totalSize,
        checksums: checksums,
      );
      final manifestBytes =
          utf8.encode(const JsonEncoder.withIndent('  ').convert(manifest.toJson()));
      archive.addFile(
        ArchiveFile('manifest.json', manifestBytes.length, manifestBytes),
      );
      archive.addFile(
        ArchiveFile('library.db', databaseBytes.length, databaseBytes),
      );

      final zipBytes = ZipEncoder().encode(archive);
      if (zipBytes == null) {
        throw const BackupException('备份文件生成失败，请重试');
      }

      final backupFolder = Directory(LibraryLocation.backupsPath);
      await backupFolder.create(recursive: true);
      final target = File('${backupFolder.path}/$fileName');
      await target.writeAsBytes(zipBytes, flush: true);

      return BackupResult(
        filePath: target.path,
        fileName: fileName,
        messageCount: manifest.messageCount,
        attachmentCount: attachmentCount,
        totalSizeBytes: totalSize,
      );
    } finally {
      if (await staging.exists()) {
        await staging.delete(recursive: true);
      }
    }
  }

  /// 生成数据库快照。
  ///
  /// VACUUM INTO 会把当前数据库完整整理并写到一个新文件，
  /// 即使此时有其他写入，读到的也是一致状态。
  /// 老版本 SQLite 不支持时退回“检查点 + 复制文件”。
  Future<void> _snapshotDatabase(File target) async {
    if (await target.exists()) {
      await target.delete();
    }
    final escaped = target.path.replaceAll("'", "''");
    try {
      await _db.customStatement("VACUUM INTO '$escaped'");
      return;
    } catch (_) {
      // 继续走兼容方案，不把“旧设备不支持”变成备份失败。
    }

    await _repository.checkpoint();
    await File(LibraryLocation.databasePath).copy(target.path);
  }

  String _safeFileName(String fileName) {
    final safe = fileName.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
    return safe.isEmpty ? 'attachment.bin' : safe;
  }

  String _timestamp(DateTime time) {
    final local = time.toLocal();
    String two(int value) => value.toString().padLeft(2, '0');
    return '${local.year}${two(local.month)}${two(local.day)}'
        '-${two(local.hour)}${two(local.minute)}${two(local.second)}';
  }
}

String newBackupId() => const Uuid().v4();
