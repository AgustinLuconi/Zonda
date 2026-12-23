import 'dart:async';
import 'dart:convert';

import 'package:zonda_chofer/src/api.dart';
import 'package:zonda_chofer/src/location.dart';
import 'package:zonda_chofer/src/outbox.dart';
import 'package:zonda_chofer/src/services.dart';

class FakeLocation implements LocationSource {
  FakeLocation({this.state = LocationState.on});

  LocationState state;
  final controller = StreamController<PositionReport>.broadcast();

  @override
  Future<LocationState> ensureReady() async => state;

  @override
  Stream<PositionReport> positions() => controller.stream;
}

final opened = <Uri>[];

/// Una imagen PNG de 1x1 píxel.
const tinyPng =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=';

DriverServices fakeServices({LocalStore? store, LocationSource? location}) => DriverServices(
      store: store ?? MemoryLocalStore(),
      location: location ?? FakeLocation(),
      takePhoto: () async => base64Decode(tinyPng),
      openUrl: (url) async {
        opened.add(url);
        return true;
      },
      showMap: false,
    );
