import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';

import 'api.dart';

/// Lo que el chofer hizo y todavía no llegó al servidor.
enum PendingKind { delivered, failed, reset, location }

class PendingAction {
  PendingAction({
    required this.id,
    required this.kind,
    required this.createdAt,
    this.stopId,
    this.reference,
    this.receivedBy,
    this.reason,
    this.photoFile,
    this.signatureFile,
    this.position,
  });

  final String id;
  final PendingKind kind;
  final DateTime createdAt;
  final String? stopId;

  /// Número del envío, para nombrarlo si el servidor rechaza la marca.
  final String? reference;
  final String? receivedBy;
  final String? reason;
  final String? photoFile;
  final String? signatureFile;
  final PositionReport? position;

  Map<String, dynamic> toJson() => {
        'id': id,
        'kind': kind.name,
        'created_at': createdAt.toUtc().toIso8601String(),
        'stop_id': stopId,
        'reference': reference,
        'received_by': receivedBy,
        'reason': reason,
        'photo_file': photoFile,
        'signature_file': signatureFile,
        'position': position?.toJson(),
      };

  factory PendingAction.fromJson(Map<String, dynamic> json) => PendingAction(
        id: json['id'] as String,
        kind: PendingKind.values.byName(json['kind'] as String),
        createdAt: DateTime.parse(json['created_at'] as String),
        stopId: json['stop_id'] as String?,
        reference: json['reference'] as String?,
        receivedBy: json['received_by'] as String?,
        reason: json['reason'] as String?,
        photoFile: json['photo_file'] as String?,
        signatureFile: json['signature_file'] as String?,
        position: json['position'] == null
            ? null
            : PositionReport.fromJson(json['position'] as Map<String, dynamic>),
      );
}

/// Dónde vive la cola en el teléfono: la lista, las fotos y firmas, y la última ruta bajada.
abstract class LocalStore {
  Future<List<PendingAction>> loadQueue();
  Future<void> saveQueue(List<PendingAction> queue);
  Future<String> saveFile(String name, Uint8List bytes);
  Future<Uint8List?> readFile(String name);
  Future<void> deleteFile(String name);
  Future<String?> loadRoute();
  Future<void> saveRoute(String json);
  Future<void> clear();
}

class FileLocalStore implements LocalStore {
  Directory? _dir;

  Future<Directory> _root() async {
    final existing = _dir;
    if (existing != null) return existing;
    final base = await getApplicationSupportDirectory();
    final dir = Directory('${base.path}/zonda');
    await dir.create(recursive: true);
    return _dir = dir;
  }

  Future<File> _file(String name) async => File('${(await _root()).path}/$name');

  @override
  Future<List<PendingAction>> loadQueue() async {
    final file = await _file('cola.json');
    if (!await file.exists()) return [];
    try {
      final data = jsonDecode(await file.readAsString()) as List<dynamic>;
      return data.map((e) => PendingAction.fromJson(e as Map<String, dynamic>)).toList();
    } on FormatException {
      return [];
    }
  }

  @override
  Future<void> saveQueue(List<PendingAction> queue) async {
    final file = await _file('cola.json');
    final tmp = await _file('cola.json.tmp');
    await tmp.writeAsString(jsonEncode(queue.map((a) => a.toJson()).toList()), flush: true);
    await tmp.rename(file.path);
  }

  @override
  Future<String> saveFile(String name, Uint8List bytes) async {
    await (await _file(name)).writeAsBytes(bytes, flush: true);
    return name;
  }

  @override
  Future<Uint8List?> readFile(String name) async {
    final file = await _file(name);
    return await file.exists() ? file.readAsBytes() : null;
  }

  @override
  Future<void> deleteFile(String name) async {
    final file = await _file(name);
    if (await file.exists()) await file.delete();
  }

  @override
  Future<String?> loadRoute() async {
    final file = await _file('ruta.json');
    return await file.exists() ? file.readAsString() : null;
  }

  @override
  Future<void> saveRoute(String json) async =>
      (await _file('ruta.json')).writeAsString(json, flush: true);

  @override
  Future<void> clear() async {
    final dir = await _root();
    if (await dir.exists()) await dir.delete(recursive: true);
    _dir = null;
  }
}

class MemoryLocalStore implements LocalStore {
  List<PendingAction> queue = [];
  final files = <String, Uint8List>{};
  String? route;

  @override
  Future<List<PendingAction>> loadQueue() async => List.of(queue);

  @override
  Future<void> saveQueue(List<PendingAction> queue) async => this.queue = List.of(queue);

  @override
  Future<String> saveFile(String name, Uint8List bytes) async {
    files[name] = bytes;
    return name;
  }

  @override
  Future<Uint8List?> readFile(String name) async => files[name];

  @override
  Future<void> deleteFile(String name) async => files.remove(name);

  @override
  Future<String?> loadRoute() async => route;

  @override
  Future<void> saveRoute(String json) async => route = json;

  @override
  Future<void> clear() async {
    queue = [];
    files.clear();
    route = null;
  }
}

/// Resultado de un intento de mandar la cola.
class FlushResult {
  const FlushResult({
    required this.sent,
    required this.rejected,
    required this.offline,
    this.delivered = const [],
  });

  final int sent;

  /// Marcas de paradas que el servidor aceptó, en orden.
  final List<PendingAction> delivered;

  /// Marcas que el servidor no aceptó (por ejemplo, el plan se canceló): no se reintentan.
  final List<String> rejected;

  /// Se cortó por falta de señal: lo que queda se manda en el próximo intento.
  final bool offline;
}

/// Cola de lo hecho sin señal. Guarda todo en el teléfono y lo manda en orden.
class Outbox {
  Outbox(this.store);

  final LocalStore store;
  List<PendingAction> _queue = [];
  bool _loaded = false;
  bool _flushing = false;
  int _seq = 0;

  List<PendingAction> get pending => List.unmodifiable(_queue);

  /// Cantidad de marcas de paradas sin mandar (la ubicación no cuenta).
  int get pendingMarks => _queue.where((a) => a.kind != PendingKind.location).length;

  Future<void> load() async {
    if (_loaded) return;
    _queue = await store.loadQueue();
    _loaded = true;
  }

  String _newId() => '${DateTime.now().microsecondsSinceEpoch}-${_seq++}';

  /// Una marca nueva de una parada reemplaza a cualquier otra que no se haya mandado.
  Future<void> addMark({
    required PendingKind kind,
    required String stopId,
    String? reference,
    String? receivedBy,
    String? reason,
    Uint8List? photo,
    Uint8List? signature,
    DateTime? at,
  }) async {
    await load();
    for (final old in _queue.where((a) => a.stopId == stopId).toList()) {
      await _drop(old);
    }
    final id = _newId();
    _queue.add(
      PendingAction(
        id: id,
        kind: kind,
        createdAt: (at ?? DateTime.now()).toUtc(),
        stopId: stopId,
        reference: reference,
        receivedBy: receivedBy,
        reason: reason,
        photoFile: photo == null ? null : await store.saveFile('$id-foto.jpg', photo),
        signatureFile:
            signature == null ? null : await store.saveFile('$id-firma.png', signature),
      ),
    );
    await store.saveQueue(_queue);
  }

  /// Solo importa la última posición: una nueva reemplaza a la que no se mandó.
  Future<void> addLocation(PositionReport position) async {
    await load();
    _queue.removeWhere((a) => a.kind == PendingKind.location);
    _queue.add(
      PendingAction(
        id: _newId(),
        kind: PendingKind.location,
        createdAt: position.recordedAt.toUtc(),
        position: position,
      ),
    );
    await store.saveQueue(_queue);
  }

  Future<void> _drop(PendingAction action) async {
    _queue.remove(action);
    if (action.photoFile != null) await store.deleteFile(action.photoFile!);
    if (action.signatureFile != null) await store.deleteFile(action.signatureFile!);
  }

  /// Manda lo pendiente en orden. Si no hay señal, para y deja el resto para después.
  Future<FlushResult> flush(ZondaApi api, String token) async {
    await load();
    if (_flushing) return const FlushResult(sent: 0, rejected: [], offline: false);
    _flushing = true;
    var sent = 0;
    final rejected = <String>[];
    final accepted = <PendingAction>[];
    try {
      while (_queue.isNotEmpty) {
        final action = _queue.first;
        try {
          await _send(api, token, action);
          sent++;
          if (action.kind != PendingKind.location) accepted.add(action);
          await _drop(action);
        } on ApiException catch (e) {
          if (e.isNetwork) {
            return FlushResult(
              sent: sent,
              rejected: rejected,
              offline: true,
              delivered: accepted,
            );
          }
          if (e.isUnauthorized) rethrow;
          if (action.kind != PendingKind.location) {
            rejected.add('${action.reference ?? 'Una parada'}: ${e.message}');
          }
          await _drop(action);
        } finally {
          await store.saveQueue(_queue);
        }
      }
      return FlushResult(
        sent: sent,
        rejected: rejected,
        offline: false,
        delivered: accepted,
      );
    } finally {
      _flushing = false;
    }
  }

  Future<void> _send(ZondaApi api, String token, PendingAction action) async {
    switch (action.kind) {
      case PendingKind.delivered:
        await api.markDelivered(
          token,
          action.stopId!,
          receivedBy: action.receivedBy,
          photo: action.photoFile == null ? null : await store.readFile(action.photoFile!),
          signature:
              action.signatureFile == null ? null : await store.readFile(action.signatureFile!),
          completedAt: action.createdAt,
        );
      case PendingKind.failed:
        await api.markFailed(
          token,
          action.stopId!,
          action.reason ?? 'Sin motivo',
          completedAt: action.createdAt,
        );
      case PendingKind.reset:
        await api.resetStop(token, action.stopId!);
      case PendingKind.location:
        await api.sendLocation(token, action.position!);
    }
  }

  /// Al salir de la cuenta se borra todo lo guardado en el teléfono.
  Future<void> clear() async {
    _queue = [];
    await store.clear();
  }
}
