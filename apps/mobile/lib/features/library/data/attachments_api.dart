import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../auth/auth_controller.dart';

/// 附件下载接口。
///
/// 接口返回的是文件流，不是 JSON，所以单独封装一个类。
/// 登录令牌由 ApiClient 的拦截器统一带上，这里不用关心。
class AttachmentsApi {
  AttachmentsApi(this._client);

  final ApiClient _client;

  Future<DownloadResponse> download(String attachmentId) {
    return _client.download('/api/v1/attachments/$attachmentId/download');
  }
}

final attachmentsApiProvider = Provider<AttachmentsApi>(
  (ref) => AttachmentsApi(ref.watch(apiClientProvider)),
);
