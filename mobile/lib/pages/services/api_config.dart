import 'package:flutter/foundation.dart';

class ApiConfig {
  ApiConfig._();

  static const _configuredBaseUrl = String.fromEnvironment('API_BASE_URL');

  static final Uri baseUri = _withTrailingSlash(
    Uri.parse(_configuredBaseUrl.isEmpty ? _defaultBaseUrl : _configuredBaseUrl),
  );

  static String get _defaultBaseUrl {
    if (kIsWeb) {
      return 'http://127.0.0.1:8000/api/v1/';
    }
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000/api/v1/';
    }
    return 'http://127.0.0.1:8000/api/v1/';
  }

  static Uri _withTrailingSlash(Uri uri) {
    if (uri.path.endsWith('/')) {
      return uri;
    }
    return uri.replace(path: '${uri.path}/');
  }
}
