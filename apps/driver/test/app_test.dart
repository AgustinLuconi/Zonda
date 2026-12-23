import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:zonda_chofer/src/api.dart';
import 'package:zonda_chofer/src/app.dart';
import 'package:zonda_chofer/src/session.dart';

import 'fake_server.dart';

AppSession _session(FakeServer server, MemorySessionStore store) => AppSession(
      store: store,
      apiFactory: (url) => ZondaApi(baseUrl: url, client: server.client),
    );

void main() {
  testWidgets('entra y ve la ruta del día', (tester) async {
    final server = FakeServer();
    final store = MemorySessionStore(serverUrl: 'http://zonda.test');
    await tester.pumpWidget(ZondaDriverApp(session: _session(server, store)));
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

  testWidgets('con un token guardado entra directo', (tester) async {
    final server = FakeServer();
    final store = MemorySessionStore(serverUrl: 'http://zonda.test', token: 'tok');
    await tester.pumpWidget(ZondaDriverApp(session: _session(server, store)));
    await tester.pumpAndSettle();
    expect(find.text('Reparto del 23/12/2026'), findsOneWidget);
  });

  testWidgets('un token vencido vuelve al login', (tester) async {
    final server = FakeServer();
    final store = MemorySessionStore(serverUrl: 'http://zonda.test', token: 'viejo');
    await tester.pumpWidget(ZondaDriverApp(session: _session(server, store)));
    await tester.pumpAndSettle();
    expect(find.text('Entrar'), findsOneWidget);
    expect(store.token, isNull);
  });

  testWidgets('sin ruta confirmada lo dice', (tester) async {
    final server = FakeServer(withRoute: false);
    final store = MemorySessionStore(serverUrl: 'http://zonda.test', token: 'tok');
    await tester.pumpWidget(ZondaDriverApp(session: _session(server, store)));
    await tester.pumpAndSettle();
    expect(find.textContaining('No tenés una ruta confirmada'), findsOneWidget);
  });

  testWidgets('salir borra la sesión', (tester) async {
    final server = FakeServer();
    final store = MemorySessionStore(serverUrl: 'http://zonda.test', token: 'tok');
    await tester.pumpWidget(ZondaDriverApp(session: _session(server, store)));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Salir'));
    await tester.pumpAndSettle();
    expect(find.text('Entrar'), findsOneWidget);
    expect(store.token, isNull);
  });
}
