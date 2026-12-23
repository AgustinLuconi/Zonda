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
  final requests = <http.Request>[];

  late final client = MockClient((request) async {
    requests.add(request);
    final path = request.url.path;
    if (path == '/api/auth/login') {
      final form = Uri.splitQueryString(request.body);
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
    return _json({'detail': 'No existe'}, 404);
  });

  static http.Response _json(Object body, [int status = 200]) => http.Response.bytes(
        utf8.encode(jsonEncode(body)),
        status,
        headers: {'content-type': 'application/json'},
      );
}
