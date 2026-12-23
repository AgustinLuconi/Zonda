import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';

/// Error con un mensaje para mostrarle al chofer tal cual.
class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  bool get isUnauthorized => statusCode == 401;

  /// No llegó al servidor (sin señal, servidor caído): vale la pena reintentar más tarde.
  bool get isNetwork => statusCode == null;

  @override
  String toString() => message;
}

/// Posición del teléfono para mandarle al servidor.
class PositionReport {
  const PositionReport({
    required this.lat,
    required this.lon,
    required this.recordedAt,
    this.accuracyM,
    this.heading,
    this.speedMps,
  });

  final double lat;
  final double lon;
  final DateTime recordedAt;
  final double? accuracyM;
  final double? heading;
  final double? speedMps;

  Map<String, dynamic> toJson() => {
        'lat': lat,
        'lon': lon,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
        if (accuracyM != null && accuracyM! >= 0) 'accuracy_m': accuracyM,
        if (heading != null && heading! >= 0 && heading! <= 360) 'heading': heading,
        if (speedMps != null && speedMps! >= 0) 'speed_mps': speedMps,
      };

  factory PositionReport.fromJson(Map<String, dynamic> json) => PositionReport(
        lat: (json['lat'] as num).toDouble(),
        lon: (json['lon'] as num).toDouble(),
        recordedAt: DateTime.parse(json['recorded_at'] as String),
        accuracyM: (json['accuracy_m'] as num?)?.toDouble(),
        heading: (json['heading'] as num?)?.toDouble(),
        speedMps: (json['speed_mps'] as num?)?.toDouble(),
      );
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

  /// La ruta del día tal como la manda el servidor, para guardarla y verla sin señal.
  Future<Map<String, dynamic>> myRouteJson(String token, {String? date}) async {
    final response = await _send(
      () => _client.get(
        _uri('/api/driver/route', date == null ? null : {'date': date}),
        headers: _auth(token),
      ),
    );
    return _decode(response) as Map<String, dynamic>;
  }

  Future<DriverDay> myRoute(String token, {String? date}) async =>
      DriverDay.fromJson(await myRouteJson(token, date: date));

  /// Marca la parada como entregada. Si se manda de nuevo, la última marca reemplaza a la otra.
  Future<void> markDelivered(
    String token,
    String stopId, {
    String? receivedBy,
    List<int>? photo,
    List<int>? signature,
    DateTime? completedAt,
  }) async {
    final request = http.MultipartRequest(
      'POST',
      _uri('/api/driver/stops/${Uri.encodeComponent(stopId)}/delivered'),
    )..headers.addAll(_auth(token));
    if (receivedBy != null && receivedBy.trim().isNotEmpty) {
      request.fields['received_by'] = receivedBy.trim();
    }
    if (completedAt != null) {
      request.fields['completed_at'] = completedAt.toUtc().toIso8601String();
    }
    if (photo != null) {
      request.files.add(http.MultipartFile.fromBytes('photo', photo, filename: 'foto.jpg'));
    }
    if (signature != null) {
      request.files.add(
        http.MultipartFile.fromBytes('signature', signature, filename: 'firma.png'),
      );
    }
    await _send(() async => http.Response.fromStream(await _client.send(request)));
  }

  Future<void> markFailed(
    String token,
    String stopId,
    String reason, {
    DateTime? completedAt,
  }) async {
    await _send(
      () => _client.post(
        _uri('/api/driver/stops/${Uri.encodeComponent(stopId)}/failed'),
        headers: {..._auth(token), 'Content-Type': 'application/json'},
        body: jsonEncode({
          'reason': reason,
          if (completedAt != null) 'completed_at': completedAt.toUtc().toIso8601String(),
        }),
      ),
    );
  }

  Future<void> resetStop(String token, String stopId) async {
    await _send(
      () => _client.post(
        _uri('/api/driver/stops/${Uri.encodeComponent(stopId)}/reset'),
        headers: _auth(token),
      ),
    );
  }

  Future<void> sendLocation(String token, PositionReport position) async {
    await _send(
      () => _client.post(
        _uri('/api/driver/location'),
        headers: {..._auth(token), 'Content-Type': 'application/json'},
        body: jsonEncode(position.toJson()),
      ),
    );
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
