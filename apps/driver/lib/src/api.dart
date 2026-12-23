import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';

/// Error con un mensaje para mostrarle al chofer tal cual.
class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  bool get isUnauthorized => statusCode == 401;

  @override
  String toString() => message;
}

class LoginResult {
  const LoginResult({required this.token, required this.user});

  final String token;
  final AppUser user;
}

/// Habla con la API de Zonda. El token se pasa en cada llamada que lo necesita.
class ZondaApi {
  ZondaApi({required String baseUrl, http.Client? client})
      : baseUrl = normalizeBaseUrl(baseUrl),
        _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  static String normalizeBaseUrl(String value) {
    var url = value.trim();
    while (url.endsWith('/')) {
      url = url.substring(0, url.length - 1);
    }
    if (url.isNotEmpty && !url.startsWith('http://') && !url.startsWith('https://')) {
      url = 'http://$url';
    }
    return url;
  }

  Uri _uri(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  Future<LoginResult> login(String email, String password) async {
    final response = await _send(
      () => _client.post(
        _uri('/api/auth/login'),
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: {'username': email.trim(), 'password': password},
      ),
    );
    final data = _decode(response) as Map<String, dynamic>;
    final user = AppUser.fromJson(data['user'] as Map<String, dynamic>);
    if (user.role != 'driver') {
      throw const ApiException(
        'Esta app es para choferes. Entrá al panel web con ese usuario.',
      );
    }
    return LoginResult(token: data['access_token'] as String, user: user);
  }

  Future<AppUser> me(String token) async {
    final response = await _send(
      () => _client.get(_uri('/api/auth/me'), headers: _auth(token)),
    );
    return AppUser.fromJson(_decode(response) as Map<String, dynamic>);
  }

  Future<DriverDay> myRoute(String token, {String? date}) async {
    final response = await _send(
      () => _client.get(
        _uri('/api/driver/route', date == null ? null : {'date': date}),
        headers: _auth(token),
      ),
    );
    return DriverDay.fromJson(_decode(response) as Map<String, dynamic>);
  }

  Map<String, String> _auth(String token) => {'Authorization': 'Bearer $token'};

  Future<http.Response> _send(Future<http.Response> Function() call) async {
    final http.Response response;
    try {
      response = await call().timeout(const Duration(seconds: 20));
    } catch (_) {
      throw const ApiException(
        'No se pudo conectar con el servidor. Revisá la señal y la dirección del servidor.',
      );
    }
    if (response.statusCode >= 400) {
      throw ApiException(errorMessage(response), statusCode: response.statusCode);
    }
    return response;
  }

  static Object? _decode(http.Response response) =>
      jsonDecode(utf8.decode(response.bodyBytes));

  /// Saca el mensaje de error que manda FastAPI en "detail" (texto o lista de errores).
  static String errorMessage(http.Response response) {
    final detail = _detail(response);
    if (detail is String && detail.isNotEmpty) return detail;
    if (detail is List && detail.isNotEmpty) {
      final first = detail.first;
      if (first is Map && first['msg'] is String) return first['msg'] as String;
    }
    if (response.statusCode == 401) return 'Tu sesión venció. Entrá de nuevo.';
    return 'El servidor respondió con un error (${response.statusCode}).';
  }

  static Object? _detail(http.Response response) {
    try {
      final body = _decode(response);
      return body is Map<String, dynamic> ? body['detail'] : null;
    } on FormatException {
      return null; // la respuesta no era JSON (por ejemplo, una página de error del proxy)
    }
  }
}
