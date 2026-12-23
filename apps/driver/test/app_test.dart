import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:zonda_chofer/src/api.dart';
import 'package:zonda_chofer/src/app.dart';
import 'package:zonda_chofer/src/location.dart';
import 'package:zonda_chofer/src/outbox.dart';
import 'package:zonda_chofer/src/session.dart';

import 'fake_server.dart';
import 'fakes.dart';

AppSession _session(FakeServer server, MemorySessionStore store) => AppSession(
      store: store,
      apiFactory: (url) => ZondaApi(baseUrl: url, client: server.client),
    );

Future<void> _openApp(
  WidgetTester tester,
  FakeServer server, {
  String? token = 'tok',
  MemoryLocalStore? local,
  FakeLocation? location,
}) async {
  final store = MemorySessionStore(serverUrl: 'http://zonda.test', token: token);
  await tester.pumpWidget(
    ZondaDriverApp(
      session: _session(server, store),
      services: fakeServices(store: local, location: location),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('entra y ve la ruta del día', (tester) async {
    final server = FakeServer();
    final store = MemorySessionStore(serverUrl: 'http://zonda.test');
    await tester.pumpWidget(
      ZondaDriverApp(session: _session(server, store), services: fakeServices()),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('email')), 'chofer@zonda.test');
    await tester.enterText(find.byKey(const Key('password')), 'mal');
    await tester.tap(find.text('Entrar'));
    await tester.pumpAndSettle();
    expect(find.text('Email o contraseña incorrectos'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('password')), 'secreta');
    await tester.tap(find.text('Entrar'));
    await tester.pumpAndSettle();

    expect(find.text('Hola, Juan'), findsOneWidget);
    expect(find.text('Reparto del 23/12/2026'), findsOneWidget);
    expect(find.textContaining('2 de 3 paradas hechas'), findsOneWidget);
    expect(find.text('Cliente 2'), findsOneWidget);
    expect(find.textContaining('No había nadie'), findsOneWidget);
    expect(store.token, 'tok');
  });

  testWidgets('un token vencido vuelve al login', (tester) async {
    await _openApp(tester, FakeServer(), token: 'viejo');
    expect(find.text('Entrar'), findsOneWidget);
  });

  testWidgets('sin ruta confirmada lo dice', (tester) async {
    await _openApp(tester, FakeServer(withRoute: false));
    expect(find.textContaining('No tenés una ruta confirmada'), findsOneWidget);
  });

  testWidgets('marca una entrega con foto y firma', (tester) async {
    final server = FakeServer();
    await _openApp(tester, server);

    await tester.tap(find.text('Cliente 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entregado'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('received-by')), 'Portero');
    await tester.tap(find.text('Sacar foto'));
    await tester.pumpAndSettle();
    await tester.drag(find.byKey(const Key('signature-pad')), const Offset(120, 30));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Marcar entregado'));
    // Pasar la firma a PNG usa el motor de imágenes, que necesita tiempo real.
    await tester.runAsync(() async {
      await tester.tap(find.text('Marcar entregado'));
      await Future<void>.delayed(const Duration(milliseconds: 300));
    });
    await tester.pumpAndSettle();

    expect(server.marks, ['delivered s2 foto firma hora']);
    expect(find.textContaining('3 de 3 paradas hechas'), findsOneWidget);
    expect(find.byKey(const Key('pending-sync')), findsNothing);
  });

  testWidgets('sin señal guarda la marca y la manda al actualizar', (tester) async {
    final server = FakeServer();
    final local = MemoryLocalStore();
    await _openApp(tester, server, local: local);
    server.online = false;

    await tester.tap(find.text('Cliente 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('No entregado'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Local cerrado'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Guardar'));
    await tester.pumpAndSettle();

    // Se ve al instante, con el aviso de que falta mandarla.
    expect(find.textContaining('3 de 3 paradas hechas'), findsOneWidget);
    expect(find.byKey(const Key('pending-sync')), findsOneWidget);
    expect(local.queue.single.kind, PendingKind.failed);
    expect(server.marks, isEmpty);

    server.online = true;
    await tester.tap(find.byTooltip('Actualizar'));
    await tester.pumpAndSettle();
    expect(server.marks, ['failed s2 Local cerrado']);
    expect(find.byKey(const Key('pending-sync')), findsNothing);
  });

  testWidgets('sin señal muestra la última ruta guardada', (tester) async {
    final server = FakeServer();
    final local = MemoryLocalStore();
    await _openApp(tester, server, local: local);
    expect(local.route, isNotNull);
    await tester.pumpWidget(const SizedBox());

    server.online = false;
    await _openApp(tester, server, local: local);
    expect(find.text('Reparto del 23/12/2026'), findsOneWidget);
    expect(find.textContaining('Sin señal'), findsOneWidget);
  });

  testWidgets('abre Google Maps y Waze con la parada', (tester) async {
    opened.clear();
    await _openApp(tester, FakeServer());
    await tester.tap(find.text('Cliente 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Waze'));
    await tester.pumpAndSettle();
    expect(opened.single.host, 'waze.com');
    expect(opened.single.queryParameters['ll'], '-32.89,-68.84');
  });

  testWidgets('manda la ubicación mientras la ruta está abierta', (tester) async {
    final server = FakeServer();
    final location = FakeLocation();
    await _openApp(tester, server, location: location);
    expect(find.textContaining('El despacho ve tu ubicación'), findsOneWidget);

    location.controller.add(
      PositionReport(lat: -32.91, lon: -68.85, recordedAt: DateTime.now().toUtc()),
    );
    await tester.pumpAndSettle();
    expect(server.locations.single['lat'], -32.91);
  });

  testWidgets('sin permiso de ubicación lo avisa', (tester) async {
    await _openApp(tester, FakeServer(), location: FakeLocation(state: LocationState.denied));
    expect(find.textContaining('no tiene permiso de ubicación'), findsOneWidget);
  });

  testWidgets('salir con marcas sin mandar pide confirmación', (tester) async {
    final server = FakeServer();
    final local = MemoryLocalStore();
    await _openApp(tester, server, local: local);
    server.online = false;
    await tester.tap(find.text('Cliente 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('No entregado'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('No había nadie'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Guardar'));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Salir'));
    await tester.pumpAndSettle();
    expect(find.text('Hay marcas sin mandar'), findsOneWidget);
    await tester.tap(find.text('Quedarme'));
    await tester.pumpAndSettle();
    expect(find.text('Reparto del 23/12/2026'), findsOneWidget);

    await tester.tap(find.byTooltip('Salir'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Salir igual'));
    // La salida sigue después de que termina de cerrarse el cuadro: se le da un cuadro más.
    await tester.pumpAndSettle();
    await tester.pump(const Duration(milliseconds: 100));
    await tester.pumpAndSettle();
    printOnFailure('cola: ${local.queue.length}');
    expect(find.text('Hay marcas sin mandar'), findsNothing);
    expect(find.text('Entrar'), findsOneWidget);
    expect(local.queue, isEmpty);
  });
}
