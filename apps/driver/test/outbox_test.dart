import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:zonda_chofer/src/api.dart';
import 'package:zonda_chofer/src/outbox.dart';

import 'fake_server.dart';

void main() {
  late FakeServer server;
  late ZondaApi api;
  late MemoryLocalStore store;
  late Outbox outbox;

  setUp(() {
    server = FakeServer();
    api = ZondaApi(baseUrl: 'http://zonda.test', client: server.client);
    store = MemoryLocalStore();
    outbox = Outbox(store);
  });

  test('sin señal guarda las marcas y las manda en orden cuando vuelve', () async {
    server.online = false;
    await outbox.addMark(
      kind: PendingKind.delivered,
      stopId: 's2',
      reference: 'ENV-2',
      receivedBy: 'Portero',
      photo: Uint8List.fromList([1, 2, 3]),
      signature: Uint8List.fromList([4, 5]),
    );
    await outbox.addMark(
      kind: PendingKind.failed,
      stopId: 's3',
      reference: 'ENV-3',
      reason: 'No había nadie',
    );
    final offline = await outbox.flush(api, 'tok');
    expect(offline.offline, isTrue);
    expect(outbox.pendingMarks, 2);
    expect(store.queue, hasLength(2));
    expect(store.files, hasLength(2));

    // Al reabrir la app la cola sigue ahí.
    final reopened = Outbox(store);
    server.online = true;
    final sent = await reopened.flush(api, 'tok');
    expect(sent.sent, 2);
    expect(sent.offline, isFalse);
    expect(server.marks, ['delivered s2 foto firma hora', 'failed s3 No había nadie']);
    expect(reopened.pendingMarks, 0);
    expect(store.files, isEmpty);
  });

  test('una marca nueva de la misma parada reemplaza a la anterior', () async {
    server.online = false;
    await outbox.addMark(kind: PendingKind.failed, stopId: 's2', reason: 'Cerrado');
    await outbox.addMark(kind: PendingKind.delivered, stopId: 's2');
    expect(outbox.pendingMarks, 1);
    server.online = true;
    await outbox.flush(api, 'tok');
    expect(server.marks, ['delivered s2 hora']);
  });

  test('solo se guarda la última ubicación', () async {
    server.online = false;
    for (var i = 0; i < 3; i++) {
      await outbox.addLocation(
        PositionReport(lat: -32.9 - i, lon: -68.8, recordedAt: DateTime.utc(2026, 12, 23, 10, i)),
      );
    }
    expect(outbox.pending, hasLength(1));
    expect(outbox.pendingMarks, 0);
    server.online = true;
    await outbox.flush(api, 'tok');
    expect(server.locations.single['lat'], -34.9);
  });

  test('una marca que el servidor rechaza no se reintenta y se avisa', () async {
    server.rejectStops.add('s9');
    await outbox.addMark(kind: PendingKind.delivered, stopId: 's9', reference: 'ENV-9');
    await outbox.addMark(kind: PendingKind.reset, stopId: 's1', reference: 'ENV-1');
    final result = await outbox.flush(api, 'tok');
    expect(result.rejected, ['ENV-9: No existe esa parada en tu ruta']);
    expect(server.marks, ['reset s1']);
    expect(outbox.pending, isEmpty);
  });

  test('con la sesión vencida no borra nada', () async {
    await outbox.addMark(kind: PendingKind.reset, stopId: 's1');
    await expectLater(outbox.flush(api, 'viejo'), throwsA(isA<ApiException>()));
    expect(outbox.pendingMarks, 1);
  });
}
