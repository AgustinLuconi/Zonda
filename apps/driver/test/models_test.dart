import 'package:flutter_test/flutter_test.dart';
import 'package:zonda_chofer/src/models.dart';

import 'fake_server.dart';

void main() {
  test('lee la ruta del día con sus paradas', () {
    final day = DriverDay.fromJson(dayJson());
    final route = day.route!;
    expect(day.vehicleName, 'Camioneta 1');
    expect(route.stops, hasLength(3));
    expect(route.doneCount, 2);
    expect(route.geometry!.first.lon, -68.83);
    expect(route.geometry!.first.lat, -32.88);
    expect(route.stops[0].status, StopStatus.delivered);
    expect(route.stops[0].timeWindow.toString(), '09:00 a 12:00');
    expect(route.stops[1].timeWindow, isNull);
    expect(route.stops[2].note, 'No había nadie');
  });

  test('un día sin ruta confirmada', () {
    final day = DriverDay.fromJson(dayJson(withRoute: false));
    expect(day.route, isNull);
  });
}
