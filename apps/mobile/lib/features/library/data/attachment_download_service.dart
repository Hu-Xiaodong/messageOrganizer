import 'dart:io';

import 'package:crypto/crypto.dart';

import '../../../core/database/app_database.dart';
import '../../../core/database/library_location.dart';
import '../../../core/network/api_client.dart';
import 'attachments_api.dart';
import 'message_repository.dart';

/// 一次批量下载的结果。
class DownloadSummary {
  const DownloadSummary({
    required this.saved,
    required this.failed,
    required this.total,
    this.lastError,
  });

  final int saved;
  final int failed;
  final int total;
  final String? lastError;

  bool get hasError => failed > 0;
}

/// 附件下载器。
///
/// 负责把服务端附件保存到当前资料库目录：
/// 1. 先下载到临时文件，校验 SHA-256；
/// 2. 校验通过才改名成正式文件，并把路径写进数据库；
/// 3. 任何一步失败都删临时文件，绝不留下“看起来下载了、其实损坏”的文件。
///
/// 为什么不直接写正式文件：
/// 磁盘满、网络中断都会让文件只写了一半。
/// 先临时文件再原子改名，可以保证正式文件要么完整，要么不存在。
class AttachmentDownloadService {
  AttachmentDownloadService(this._repository, this._api);

  final MessageRepository _repository;
  final AttachmentsApi _api;

  /// 下载全部“未保存且未过期”的附件。
  Future<DownloadSummary> downloadPending({
    void Function(int done, int total)? onProgress,
  }) async {
    final pending = await _repository.pendingAttachments();
    var saved = 0;
    var failed = 0;
    String? lastError;

    for (var index = 0; index < pending.length; index++) {
      try {
        await downloadOne(pending[index]);
        saved++;
      } on _AttachmentExpired {
        // 410 已经由下载器写回 purged，不计入“失败”，避免用户看到一堆报错。
      } catch (error) {
        failed++;
        lastError = error is ApiException
            ? (error.statusCode == 404
                ? '云端附件文件缺失，无法保存'
                : error.message)
            : '附件下载失败，请稍后重试';
      }
      onProgress?.call(index + 1, pending.length);
    }

    return DownloadSummary(
      saved: saved,
      failed: failed,
      total: pending.length,
      lastError: lastError,
    );
  }

  /// 下载一条附件。已存在且校验一致时直接复用，不重复下载。
  Future<void> downloadOne(AttachmentRow attachment) async {
    if (attachment.purgeState == 'purged') {
      throw const _AttachmentExpired();
    }

    final folder = Directory(LibraryLocation.attachmentsPath);
    await folder.create(recursive: true);

    final fileName = _targetFileName(attachment);
    final target = File('${folder.path}/$fileName');

    // 本机已有文件且校验一致：只需要补数据库路径，省一次网络请求。
    if (await target.exists()) {
      final existingHash = await _sha256OfFile(target);
      if (existingHash == attachment.checksum.toLowerCase()) {
        await _repository.markAttachmentDownloaded(
          attachmentId: attachment.attachmentId,
          localPath: target.path,
          checksum: existingHash,
          fileSize: await target.length(),
        );
        return;
      }
    }

    final DownloadResponse response;
    try {
      response = await _api.download(attachment.attachmentId);
    } on ApiException catch (error) {
      if (error.statusCode == 410) {
        await _repository.markAttachmentPurged(attachment.attachmentId);
        throw const _AttachmentExpired();
      }
      rethrow;
    }

    final bytes = response.bytes;
    final actualHash = sha256.convert(bytes).toString();
    final expectedHash =
        (response.headers['x-attachment-checksum'] ?? attachment.checksum)
            .toLowerCase();
    if (expectedHash.isNotEmpty && actualHash != expectedHash) {
      throw StateError('附件校验失败，文件可能不完整，请重试');
    }

    final tempDir = Directory('${folder.path}/.tmp');
    await tempDir.create(recursive: true);
    final temp = File('${tempDir.path}/${attachment.attachmentId}.part');
    try {
      await temp.writeAsBytes(bytes, flush: true);
      // 目标文件可能已存在但内容不对（上次下载中断），先删掉再改名。
      if (await target.exists()) {
        await target.delete();
      }
      await temp.rename(target.path);
    } catch (_) {
      if (await temp.exists()) {
        await temp.delete();
      }
      rethrow;
    }

    await _repository.markAttachmentDownloaded(
      attachmentId: attachment.attachmentId,
      localPath: target.path,
      checksum: actualHash,
      fileSize: bytes.length,
    );
  }

  String _targetFileName(AttachmentRow attachment) {
    final safeName =
        attachment.fileName.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
    // 附件 ID 做前缀，避免不同消息里有同名文件互相覆盖。
    return '${attachment.attachmentId}_$safeName';
  }

  Future<String> _sha256OfFile(File file) async {
    final digest = await sha256.bind(file.openRead()).first;
    return digest.toString();
  }
}

class _AttachmentExpired implements Exception {
  const _AttachmentExpired();
}
