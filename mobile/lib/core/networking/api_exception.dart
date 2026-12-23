import 'package:dio/dio.dart';

enum ApiErrorKind { offline, timeout, unauthorized, notFound, validation, unavailable, server, unknown }

class ApiException implements Exception {
  const ApiException(this.kind, this.message, {this.statusCode});

  final ApiErrorKind kind;
  final String message; // server detail when available (English, technical)
  final int? statusCode;

  factory ApiException.fromDio(DioException e) {
    final code = e.response?.statusCode;
    final data = e.response?.data;
    final detail = data is Map && data['detail'] != null ? data['detail'].toString() : (e.message ?? '');
    switch (e.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.sendTimeout:
        return ApiException(ApiErrorKind.timeout, detail);
      case DioExceptionType.connectionError:
        return ApiException(ApiErrorKind.offline, detail);
      default:
        break;
    }
    if (code == null) return ApiException(ApiErrorKind.offline, detail);
    if (code == 401 || code == 403) return ApiException(ApiErrorKind.unauthorized, detail, statusCode: code);
    if (code == 404) return ApiException(ApiErrorKind.notFound, detail, statusCode: code);
    if (code == 413 || code == 415 || code == 422 || code == 400) {
      return ApiException(ApiErrorKind.validation, detail, statusCode: code);
    }
    if (code == 503) return ApiException(ApiErrorKind.unavailable, detail, statusCode: code);
    return ApiException(ApiErrorKind.server, detail, statusCode: code);
  }

  @override
  String toString() => 'ApiException($kind, $statusCode, $message)';
}
