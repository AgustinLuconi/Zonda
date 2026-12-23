import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';

import 'api.dart';
import 'location.dart';
import 'models.dart';
import 'outbox.dart';
import 'session.dart';

/// Estado de la pantalla de la ruta: la ruta del día, las marcas sin mandar y la ubicación.
///
/// Todo lo que hace el chofer se guarda primero en el teléfono y se ve al instante. Después se
/// manda al servidor; si no hay señal, se reintenta cada [retryEvery] y al actualizar.
class RouteController extends ChangeNotifier {
  RouteController({
    required this.session,
    required this.outbox,
    required this.location,
    this.retryEvery = const Duration(seconds: 30),
    this.minLocationGap = const Duration(seconds: 30),
  });

  final AppSession session;
  final Outbox outbox;
  final LocationSource location;
  final Duration retryEvery;
  final Duration minLocationGap;

  DriverDay? _serverDay;
  bool loading = false;
  bool offline = false;
  String? error;
  final notices = <String>[];
  LocationState locationState = LocationState.off;
  DateTime? lastLocationSent;

  /// Última posición del teléfono, para dibujarla en el mapa.
  PositionReport? lastPosition;

  Timer? _retry;
  StreamSubscription<PositionReport>? _positions;
  DateTime? _lastQueued;
  bool _disposed = false;

  int get pendingMarks => outbox.pendingMarks;

  /// La ruta con las marcas que todavía no llegaron al servidor ya aplicadas.
  DriverDay? get day {
    final day = _serverDay;
    if (day == null) return null;
    return applyMarks(day, outbox.pending);
  }

  bool isPending(String stopId) => outbox.pending.any((a) => a.stopId == stopId);

  void _changed() {
    if (!_disposed) notifyListeners();
  }

  /// Muestra la última ruta guardada (sirve sin señal) y después trae la del servidor.
  Future<void> start() async {
    await outbox.load();
    final cached = await outbox.store.loadRoute();
    if (cached != null && _serverDay == null) {
      try {
        _serverDay = DriverDay.fromJson(jsonDecode(cached) as Map<String, dynamic>);
      } on Object {
        _serverDay = null;
      }
    }
    _changed();
    _retry = Timer.periodic(retryEvery, (_) {
      if (outbox.pending.isNotEmpty) unawaited(sync());
    });
    await refresh();
  }

  String? get _token => session.token;

  /// Manda lo pendiente y vuelve a bajar la ruta.
  Future<void> refresh() async {
    final token = _token;
    if (token == null) return;
    loading = true;
    error = null;
    _changed();
    try {
      await sync();
      final json = await session.api.myRouteJson(token);
      _serverDay = DriverDay.fromJson(json);
      await outbox.store.saveRoute(jsonEncode(json));
      offline = false;
    } on ApiException catch (e) {
      if (e.isUnauthorized) {
        await session.signOut();
        return;
      }
      offline = e.isNetwork;
      error = e.isNetwork
          ? (_serverDay == null
              ? e.message
              : 'Sin señal. Ves la última ruta que bajaste y tus marcas se guardan en el teléfono.')
          : e.message;
    } finally {
      loading = false;
      _changed();
    }
  }

  /// Manda la cola. Devuelve si quedó todo enviado.
  Future<bool> sync() async {
    final token = _token;
    if (token == null) return false;
    try {
      final result = await outbox.flush(session.api, token);
      // Lo que el servidor aceptó queda en la ruta hasta la próxima vez que se baje.
      final day = _serverDay;
      if (day != null && result.delivered.isNotEmpty) {
        _serverDay = applyMarks(day, result.delivered);
      }
      notices.addAll(result.rejected);
      offline = result.offline;
      if (result.sent > 0 && !result.offline && result.rejected.isEmpty) error = null;
      return !result.offline;
    } on ApiException catch (e) {
      if (e.isUnauthorized) await session.signOut();
      return false;
    } finally {
      _changed();
    }
  }

  Future<void> markDelivered(
    DriverStop stop, {
    String? receivedBy,
    Uint8List? photo,
    Uint8List? signature,
  }) async {
    await outbox.addMark(
      kind: PendingKind.delivered,
      stopId: stop.id,
      reference: stop.reference,
      receivedBy: receivedBy,
      photo: photo,
      signature: signature,
    );
    _changed();
    await sync();
  }

  Future<void> markFailed(DriverStop stop, String reason) async {
    await outbox.addMark(
      kind: PendingKind.failed,
      stopId: stop.id,
      reference: stop.reference,
      reason: reason,
    );
    _changed();
    await sync();
  }

  Future<void> resetStop(DriverStop stop) async {
    await outbox.addMark(kind: PendingKind.reset, stopId: stop.id, reference: stop.reference);
    _changed();
    await sync();
  }

  void dismissNotices() {
    notices.clear();
    _changed();
  }

  /// Empieza a mandar la ubicación mientras la pantalla de la ruta está abierta.
  Future<void> startLocation() async {
    if (_positions != null) return;
    locationState = LocationState.starting;
    _changed();
    final ready = await location.ensureReady();
    locationState = ready;
    _changed();
    if (ready != LocationState.on || _disposed) return;
    _positions = location.positions().listen(reportPosition, onError: (Object _) {
      locationState = LocationState.off;
      _positions = null;
      _changed();
    });
  }

  Future<void> stopLocation() async {
    await _positions?.cancel();
    _positions = null;
    locationState = LocationState.off;
    _changed();
  }

  /// Guarda la posición (como mucho una cada [minLocationGap]) y la manda.
  Future<void> reportPosition(PositionReport position) async {
    lastPosition = position;
    _changed();
    final last = _lastQueued;
    if (last != null && position.recordedAt.difference(last) < minLocationGap) return;
    _lastQueued = position.recordedAt;
    await outbox.addLocation(position);
    await sync();
    if (!outbox.pending.any((a) => a.kind == PendingKind.location)) {
      lastLocationSent = position.recordedAt;
      _changed();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _retry?.cancel();
    _positions?.cancel();
    super.dispose();
  }
}

/// Aplica marcas de paradas a la ruta, en orden: la última de cada parada es la que vale.
DriverDay applyMarks(DriverDay day, Iterable<PendingAction> actions) {
  final route = day.route;
  if (route == null) return day;
  final marks = <String, PendingAction>{
    for (final a in actions)
      if (a.kind != PendingKind.location && a.stopId != null) a.stopId!: a,
  };
  if (marks.isEmpty) return day;
  final stops = route.stops.map((stop) {
    final mark = marks[stop.id];
    if (mark == null) return stop;
    return switch (mark.kind) {
      PendingKind.delivered => stop.withOutcome(
          status: StopStatus.delivered,
          receivedBy: mark.receivedBy,
          hasPhoto: mark.photoFile != null,
          hasSignature: mark.signatureFile != null,
        ),
      PendingKind.failed => stop.withOutcome(status: StopStatus.failed, note: mark.reason),
      _ => stop.withOutcome(status: StopStatus.pending),
    };
  }).toList();
  return DriverDay(
    serviceDate: day.serviceDate,
    vehicleName: day.vehicleName,
    route: route.withStops(stops),
  );
}
