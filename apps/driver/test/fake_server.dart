import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const driverUser = {
  'id': 'u1',
  'email': 'chofer@zonda.test',
  'full_name': 'Juan Pérez',
  'role': 'driver',
  'is_active': true,
};

Map<String, dynamic> stopJson(String id, int sequence, {String status = 'pending'}) => {
      'id': id,
      'sequence': sequence,
      'reference': 'ENV-$sequence',
      'recipient_name': 'Cliente $sequence',
      'address': 'San Martín ${sequence}00, Mendoza',
      'location': {'lat': -32.89, 'lon': -68.84},
      'arrival': '09:${sequence}0',
      'time_window': sequence == 1 ? {'start': '09:00', 'end': '12:00'} : null,
      'weight_kg': 2.5,
      'status': status,
      'note': status == 'failed' ? 'No había nadie' : null,
      'received_by': null,
      'has_photo': false,
      'has_signature': false,
    };

Map<String, dynamic> dayJson({bool withRoute = true}) => {
      'service_date': '2026-12-23',
      'vehicle_name': 'Camioneta 1',
      'route': withRoute
          ? {
              'plan_name': 'Reparto del 23/12/2026',
              'vehicle_name': 'Camioneta 1',
              'depot': {'lat': -32.88, 'lon': -68.83},
              'depot_name': 'Depósito Centro',
              'start': '08:00',
              'end': '12:30',
              'distance_m': 23400,
              'geometry': [
                [-68.83, -32.88],
                [-68.84, -32.89],
              ],
              'stops': [
                stopJson('s1', 1, status: 'delivered'),
                stopJson('s2', 2),
                stopJson('s3', 3, status: 'failed'),
              ],
            }
          : null,
    };

/// Servidor de mentira: contraseña "secreta", token "tok".
class FakeServer {
  FakeServer({this.withRoute = true, this.routeStatus = 200});

  bool withRoute;
  int routeStatus;

  /// Si es false, simula que no hay señal.
  bool online = true;
  final requests = <http.BaseRequest>[];
  final bodies = <String>[];

  /// Marcas que llegaron: "delivered s2", "failed s2 No había nadie", "reset s1".
  final marks = <String>[];
  final locations = <Map<String, dynamic>>[];

  /// Paradas que el servidor rechaza (por ejemplo, de un plan cancelado).
  final rejectStops = <String>{};

  late final client = MockClient.streaming((request, bodyStream) async {
    if (!online) throw http.ClientException('sin señal');
    final bytes = await bodyStream.toBytes();
    requests.add(request);
    final response = await _handle(request, bytes);
    return http.StreamedResponse(
      Stream.value(response.bodyBytes),
      response.statusCode,
      headers: response.headers,
    );
  });

  Future<http.Response> _handle(http.BaseRequest request, List<int> bytes) async {
    final body = utf8.decode(bytes, allowMalformed: true);
    bodies.add(body);
    final path = request.url.path;
    if (path == '/api/auth/login') {
      final form = Uri.splitQueryString(body);
      if (form['password'] != 'secreta') {
        return _json({'detail': 'Email o contraseña incorrectos'}, 401);
      }
      return _json({
        'access_token': 'tok',
        'token_type': 'bearer',
        'expires_in': 3600,
        'user': driverUser,
      });
    }
    if (request.headers['Authorization'] != 'Bearer tok') {
      return _json({'detail': 'No autenticado'}, 401);
    }
    if (path == '/api/auth/me') return _json(driverUser);
    if (path == '/api/driver/route') {
      if (routeStatus != 200) return _json({'detail': 'Falla'}, routeStatus);
      return _json(dayJson(withRoute: withRoute));
    }
    final stopAction = RegExp(r'^/api/driver/stops/([^/]+)/(delivered|failed|reset)$')
        .firstMatch(path);
    if (stopAction != null && request.method == 'POST') {
      final id = stopAction.group(1)!;
      final kind = stopAction.group(2)!;
      if (rejectStops.contains(id)) {
        return _json({'detail': 'No existe esa parada en tu ruta'}, 404);
      }
      if (kind == 'failed') {
        final data = jsonDecode(body) as Map<String, dynamic>;
        marks.add('failed $id ${data['reason']}');
      } else if (kind == 'delivered') {
        final hasPhoto = body.contains('name="photo"');
        final hasSignature = body.contains('name="signature"');
        final hasTime = body.contains('name="completed_at"');
        marks.add(
          'delivered $id${hasPhoto ? ' foto' : ''}${hasSignature ? ' firma' : ''}'
          '${hasTime ? ' hora' : ''}',
        );
      } else {
        marks.add('reset $id');
      }
      return _json(stopJson(id, 1, status: kind == 'reset' ? 'pending' : kind));
    }
    if (path == '/api/driver/location' && request.method == 'POST') {
      locations.add(jsonDecode(body) as Map<String, dynamic>);
      return http.Response('', 204);
    }
    return _json({'detail': 'No existe'}, 404);
  }

  static http.Response _json(Object body, [int status = 200]) => http.Response.bytes(
        utf8.encode(jsonEncode(body)),
        status,
        headers: {'content-type': 'application/json'},
      );
}
