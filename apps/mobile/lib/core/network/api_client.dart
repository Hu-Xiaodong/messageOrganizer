import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../auth/token_store.dart';
import '../config/app_config.dart';

/// 下载接口的返回：文件字节 + 响应头。
///
/// 响应头里带 X-Attachment-Checksum（服务端算好的 SHA-256），
/// 下载完成后手机要重新计算并比对，不能只看“请求成功”。
class DownloadResponse {
  const DownloadResponse({required this.bytes, required this.headers});

  final Uint8List bytes;
  final Map<String, String> headers;
}

/// 接口错误的统一表示。
///
/// 服务端出错时返回 {code, message, details, request_id}；
/// 网络错误没有这个结构，就用 code=NETWORK_ERROR 表示。
class ApiException implements Exception {
  const ApiException({
    required this.code,
    required this.message,
    this.statusCode,
    this.details = const {},
  });

  final String code;
  final String message;
  final int? statusCode;
  final Map<String, dynamic> details;

  @override
  String toString() => message;
}

/// 统一的 HTTP 客户端。
///
/// 所有请求都经过这里，好处是：
/// - 自动带上 Authorization 头（登录令牌）。
/// - 统一把服务端错误转成 ApiException，页面只处理一种异常。
/// - 统一设置超时，避免网络差时界面一直转圈。
class ApiClient {
  ApiClient(this._tokenStore)
      : _dio = Dio(
          BaseOptions(
            baseUrl: AppConfig.apiBaseUrl,
            connectTimeout: const Duration(seconds: 10),
            receiveTimeout: const Duration(seconds: 15),
            contentType: 'application/json',
          ),
        ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await _tokenStore.readToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
      ),
    );
  }

  final Dio _dio;
  final TokenStore _tokenStore;

  Future<Map<String, dynamic>> get(
    String path, {
    Map<String, dynamic>? query,
  }) async {
    return _request(() => _dio.get<dynamic>(path, queryParameters: query));
  }

  Future<Map<String, dynamic>> post(
    String path, {
    Object? data,
  }) async {
    return _request(() => _dio.post<dynamic>(path, data: data));
  }

  /// 下载二进制文件。
  ///
  /// 为什么要单独一个方法：
  /// 普通请求把响应当 JSON 解析；附件可能是图片、PDF、语音，
  /// 必须用 ResponseType.bytes 原样拿字节，并且接收超时要更长。
  Future<DownloadResponse> download(String path) async {
    try {
      final response = await _dio.get<List<int>>(
        path,
        options: Options(
          responseType: ResponseType.bytes,
          receiveTimeout: const Duration(minutes: 2),
        ),
      );
      return DownloadResponse(
        bytes: Uint8List.fromList(response.data ?? const []),
        headers: {
          for (final entry in response.headers.map.entries)
            entry.key.toLowerCase(): entry.value.join(','),
        },
      );
    } on DioException catch (error) {
      throw _toApiException(error);
    }
  }

  Future<Map<String, dynamic>> _request(
    Future<Response<dynamic>> Function() send,
  ) async {
    try {
      final response = await send();
      final data = response.data;
      if (data is Map<String, dynamic>) {
        return data;
      }
      return {};
    } on DioException catch (error) {
      throw _toApiException(error);
    }
  }

  ApiException _toApiException(DioException error) {
    final response = error.response;
    var data = response?.data;

    // 下载接口用字节模式接收，服务端返回的错误 JSON 也会是字节。
    // 这里先尝试解码，才能把“附件已过期”等业务提示原样给用户。
    if (data is List<int>) {
      try {
        data = jsonDecode(utf8.decode(data));
      } catch (_) {
        // 不是 JSON 就保持原样，走下面的通用网络错误。
      }
    }

    if (data is Map<String, dynamic>) {
      final details = data['details'];
      return ApiException(
        code: (data['code'] as String?) ?? 'HTTP_ERROR',
        message: (data['message'] as String?) ?? '请求失败，请稍后重试',
        statusCode: response?.statusCode,
        details: details is Map<String, dynamic> ? details : const {},
      );
    }

    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return const ApiException(
          code: 'NETWORK_TIMEOUT',
          message: '网络超时，请检查网络后重试',
        );
      case DioExceptionType.connectionError:
        return const ApiException(
          code: 'NETWORK_ERROR',
          message: '无法连接服务器，请检查网络或服务地址',
        );
      default:
        return ApiException(
          code: 'NETWORK_ERROR',
          message: '网络异常，请稍后重试',
          statusCode: response?.statusCode,
        );
    }
  }
}
