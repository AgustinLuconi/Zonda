import 'dart:async';

import 'package:geolocator/geolocator.dart';

import 'api.dart';

enum LocationState { off, starting, on, denied, disabled }

/// De dónde salen las posiciones del teléfono. En las pruebas se reemplaza por una de mentira.
abstract class LocationSource {
  /// Pide permiso si hace falta. Devuelve por qué no se puede, o [LocationState.on].
  Future<LocationState> ensureReady();
  Stream<PositionReport> positions();
}

class DeviceLocationSource implements LocationSource {
  @override
  Future<LocationState> ensureReady() async {
    if (!await Geolocator.isLocationServiceEnabled()) return LocationState.disabled;
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever ||
        permission == LocationPermission.unableToDetermine) {
      return LocationState.denied;
    }
    return LocationState.on;
  }

  @override
  Stream<PositionReport> positions() => Geolocator.getPositionStream(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          distanceFilter: 25,
        ),
      ).map(
        (p) => PositionReport(
          lat: p.latitude,
          lon: p.longitude,
          recordedAt: p.timestamp,
          accuracyM: p.accuracy,
          heading: p.heading,
          speedMps: p.speed,
        ),
      );
}
