import 'dart:async';

import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../location.dart';
import '../models.dart';
import '../outbox.dart';
import '../route_controller.dart';
import '../services.dart';
import '../session.dart';
import 'deliver_screen.dart';
import 'route_map.dart';

/// La ruta confirmada del día: resumen, mapa y paradas en orden.
class RouteScreen extends StatefulWidget {
  const RouteScreen({super.key, required this.session, required this.services});

  final AppSession session;
  final DriverServices services;

  @override
  State<RouteScreen> createState() => _RouteScreenState();
}

class _RouteScreenState extends State<RouteScreen> {
  late final RouteController _route = RouteController(
    session: widget.session,
    outbox: Outbox(widget.services.store),
    location: widget.services.location,
  );

  @override
  void initState() {
    super.initState();
    unawaited(_boot());
  }

  Future<void> _boot() async {
    await _route.start();
    if (mounted && _route.day?.route != null) await _route.startLocation();
  }

  @override
  void dispose() {
    _route.dispose();
    super.dispose();
  }

  Future<void> _signOut() async {
    final pending = _route.pendingMarks;
    if (pending > 0) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Hay marcas sin mandar'),
          content: Text(
            pending == 1
                ? 'Una entrega todavía no llegó al servidor. Si salís, se pierde.'
                : '$pending entregas todavía no llegaron al servidor. Si salís, se pierden.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Quedarme'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Salir igual'),
            ),
          ],
        ),
      );
      if (ok != true) return;
    }
    // Al salir se cierra esta pantalla, que corta la ubicación y los reintentos.
    await _route.outbox.clear();
    await widget.session.signOut();
  }

  @override
  Widget build(BuildContext context) {
    final name = widget.session.user?.fullName;
    return ListenableBuilder(
      listenable: _route,
      builder: (context, _) => Scaffold(
        appBar: AppBar(
          title: Text(name == null ? 'Mi ruta' : 'Hola, ${name.split(' ').first}'),
          actions: [
            IconButton(
              tooltip: 'Actualizar',
              icon: const Icon(Icons.refresh),
              onPressed: _route.loading ? null : _route.refresh,
            ),
            IconButton(tooltip: 'Salir', icon: const Icon(Icons.logout), onPressed: _signOut),
          ],
        ),
        body: RefreshIndicator(onRefresh: _route.refresh, child: _body(context)),
      ),
    );
  }

  Widget _body(BuildContext context) {
    final day = _route.day;
    if (day == null) {
      if (_route.loading || _route.error == null) {
        return const Center(child: CircularProgressIndicator());
      }
      return _Message(
        icon: Icons.cloud_off,
        text: _route.error!,
        action: FilledButton(onPressed: _route.refresh, child: const Text('Probar de nuevo')),
      );
    }
    final route = day.route;
    if (route == null) {
      return _Message(
        icon: Icons.event_available,
        text: day.vehicleName == null
            ? 'Todavía no tenés un vehículo asignado. Avisale al despacho.'
            : 'No tenés una ruta confirmada para hoy con ${day.vehicleName}.',
      );
    }
    final me = _route.lastPosition;
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.only(bottom: 24),
      children: [
        if (_route.error != null)
          MaterialBanner(
            content: Text(_route.error!),
            actions: [
              TextButton(onPressed: _route.refresh, child: const Text('Reintentar')),
            ],
          ),
        if (_route.notices.isNotEmpty)
          MaterialBanner(
            key: const Key('rejected'),
            content: Text(
              'El servidor no aceptó estas marcas:\n${_route.notices.join('\n')}',
            ),
            actions: [
              TextButton(onPressed: _route.dismissNotices, child: const Text('Entendido')),
            ],
          ),
        _RouteSummary(route: route, controller: _route),
        if (widget.services.showMap)
          SizedBox(
            height: 240,
            child: RouteMapView(
              route: route,
              me: me == null ? null : LatLng(me.lat, me.lon),
              onStopTap: _openStop,
            ),
          ),
        const Divider(height: 1),
        for (final stop in route.stops)
          _StopTile(
            stop: stop,
            pendingSync: _route.isPending(stop.id),
            onTap: () => _openStop(stop),
          ),
      ],
    );
  }

  Future<void> _openStop(DriverStop stop) async {
    final action = await showModalBottomSheet<_StopAction>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) => _StopSheet(stop: stop, pendingSync: _route.isPending(stop.id)),
    );
    if (action == null || !mounted) return;
    switch (action) {
      case _StopAction.googleMaps:
        await _open(googleMapsUrl(stop.location.lat, stop.location.lon));
      case _StopAction.waze:
        await _open(wazeUrl(stop.location.lat, stop.location.lon));
      case _StopAction.delivered:
        final proof = await Navigator.of(context).push<DeliveryProof>(
          MaterialPageRoute(
            builder: (_) => DeliverScreen(stop: stop, takePhoto: widget.services.takePhoto),
          ),
        );
        if (proof == null) return;
        await _route.markDelivered(
          stop,
          receivedBy: proof.receivedBy,
          photo: proof.photo,
          signature: proof.signature,
        );
        _saved('Entrega de ${stop.reference} guardada');
      case _StopAction.failed:
        if (!mounted) return;
        final reason = await showDialog<String>(
          context: context,
          builder: (_) => const _FailDialog(),
        );
        if (reason == null) return;
        await _route.markFailed(stop, reason);
        _saved('${stop.reference} marcada como no entregada');
      case _StopAction.reset:
        await _route.resetStop(stop);
        _saved('${stop.reference} vuelve a pendiente');
    }
  }

  void _saved(String text) {
    if (!mounted) return;
    final note = _route.pendingMarks > 0 ? '$text. Se manda cuando vuelva la señal.' : '$text.';
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(note)));
  }

  Future<void> _open(Uri url) async {
    var opened = false;
    try {
      opened = await widget.services.openUrl(url);
    } on Object {
      opened = false;
    }
    if (!opened && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No se pudo abrir el mapa en este teléfono.')),
      );
    }
  }
}

enum _StopAction { googleMaps, waze, delivered, failed, reset }

class _RouteSummary extends StatelessWidget {
  const _RouteSummary({required this.route, required this.controller});

  final DriverRoute route;
  final RouteController controller;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final km = (route.distanceM / 1000).toStringAsFixed(1);
    final pending = controller.pendingMarks;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(route.planName, style: theme.textTheme.titleLarge),
          const SizedBox(height: 4),
          Text('${route.vehicleName} · sale de ${route.depotName}'),
          const SizedBox(height: 8),
          Text(
            '${route.doneCount} de ${route.stops.length} paradas hechas · '
            '${route.start} a ${route.end} · $km km',
            style: theme.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 8),
          LinearProgressIndicator(
            value: route.stops.isEmpty ? 0 : route.doneCount / route.stops.length,
          ),
          const SizedBox(height: 8),
          if (pending > 0)
            Row(
              key: const Key('pending-sync'),
              children: [
                const Icon(Icons.cloud_upload_outlined, size: 18),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    pending == 1
                        ? '1 marca sin mandar. Se manda sola cuando vuelva la señal.'
                        : '$pending marcas sin mandar. Se mandan solas cuando vuelva la señal.',
                  ),
                ),
              ],
            ),
          _LocationLine(controller: controller),
        ],
      ),
    );
  }
}

class _LocationLine extends StatelessWidget {
  const _LocationLine({required this.controller});

  final RouteController controller;

  @override
  Widget build(BuildContext context) {
    final (IconData icon, String text) = switch (controller.locationState) {
      LocationState.on => (Icons.my_location, 'El despacho ve tu ubicación mientras la app está abierta.'),
      LocationState.starting => (Icons.location_searching, 'Buscando tu ubicación…'),
      LocationState.denied => (Icons.location_disabled, 'La app no tiene permiso de ubicación.'),
      LocationState.disabled => (Icons.location_off, 'La ubicación del teléfono está apagada.'),
      LocationState.off => (Icons.location_off, 'No se está mandando tu ubicación.'),
    };
    final canRetry = controller.locationState != LocationState.on &&
        controller.locationState != LocationState.starting;
    return Row(
      children: [
        Icon(icon, size: 18),
        const SizedBox(width: 6),
        Expanded(child: Text(text, key: const Key('location-state'))),
        if (canRetry)
          TextButton(onPressed: controller.startLocation, child: const Text('Activar')),
      ],
    );
  }
}

class _StopTile extends StatelessWidget {
  const _StopTile({required this.stop, required this.pendingSync, required this.onTap});

  final DriverStop stop;
  final bool pendingSync;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final details = <String>[
      'Llegada ${stop.arrival}',
      if (stop.timeWindow != null) 'recibe de ${stop.timeWindow}',
      stop.status.label,
      if (stop.status == StopStatus.failed && stop.note != null) stop.note!,
    ];
    return ListTile(
      key: Key('stop-${stop.id}'),
      onTap: onTap,
      leading: CircleAvatar(
        backgroundColor: stopColor(context, stop.status),
        foregroundColor: Colors.white,
        child: Text('${stop.sequence}'),
      ),
      title: Text(stop.recipientName),
      subtitle: Text('${stop.address}\n${details.join(' · ')}'),
      isThreeLine: true,
      trailing: pendingSync
          ? const Tooltip(
              message: 'Sin mandar todavía',
              child: Icon(Icons.cloud_upload_outlined),
            )
          : null,
    );
  }
}

class _StopSheet extends StatelessWidget {
  const _StopSheet({required this.stop, required this.pendingSync});

  final DriverStop stop;
  final bool pendingSync;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    void pick(_StopAction action) => Navigator.pop(context, action);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              '${stop.sequence}. ${stop.recipientName}',
              style: theme.textTheme.titleLarge,
            ),
            Text(stop.address),
            const SizedBox(height: 4),
            Text(
              [
                stop.reference,
                'llegada ${stop.arrival}',
                if (stop.timeWindow != null) 'recibe de ${stop.timeWindow}',
                '${stop.weightKg.toStringAsFixed(1)} kg',
              ].join(' · '),
            ),
            if (stop.isDone) ...[
              const SizedBox(height: 8),
              Text(
                [
                  stop.status.label,
                  if (stop.receivedBy != null) 'recibió ${stop.receivedBy}',
                  if (stop.hasPhoto) 'con foto',
                  if (stop.hasSignature) 'con firma',
                  if (stop.note != null) stop.note!,
                  if (pendingSync) 'sin mandar todavía',
                ].join(' · '),
                style: theme.textTheme.bodyMedium?.copyWith(fontWeight: FontWeight.w600),
              ),
            ],
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => pick(_StopAction.googleMaps),
                    icon: const Icon(Icons.directions),
                    label: const Text('Google Maps'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => pick(_StopAction.waze),
                    icon: const Icon(Icons.navigation),
                    label: const Text('Waze'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            if (!stop.isDone) ...[
              FilledButton.icon(
                onPressed: () => pick(_StopAction.delivered),
                icon: const Icon(Icons.check_circle),
                label: const Text('Entregado'),
              ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: () => pick(_StopAction.failed),
                icon: const Icon(Icons.cancel),
                label: const Text('No entregado'),
              ),
            ] else
              OutlinedButton.icon(
                onPressed: () => pick(_StopAction.reset),
                icon: const Icon(Icons.undo),
                label: const Text('Deshacer marca'),
              ),
          ],
        ),
      ),
    );
  }
}

class _FailDialog extends StatefulWidget {
  const _FailDialog();

  @override
  State<_FailDialog> createState() => _FailDialogState();
}

class _FailDialogState extends State<_FailDialog> {
  static const _reasons = [
    'No había nadie',
    'Dirección incorrecta',
    'El cliente lo rechazó',
    'Local cerrado',
  ];
  final _other = TextEditingController();
  String? _picked;

  @override
  void dispose() {
    _other.dispose();
    super.dispose();
  }

  String? get _reason {
    final other = _other.text.trim();
    return other.isNotEmpty ? other : _picked;
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('¿Por qué no se entregó?'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final r in _reasons)
                  ChoiceChip(
                    label: Text(r),
                    selected: _picked == r,
                    onSelected: (_) => setState(() => _picked = r),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              key: const Key('fail-other'),
              controller: _other,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                labelText: 'Otro motivo',
                border: OutlineInputBorder(),
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
        FilledButton(
          onPressed: _reason == null ? null : () => Navigator.pop(context, _reason),
          child: const Text('Guardar'),
        ),
      ],
    );
  }
}

class _Message extends StatelessWidget {
  const _Message({required this.icon, required this.text, this.action});

  final IconData icon;
  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(32),
      children: [
        const SizedBox(height: 80),
        Icon(icon, size: 48),
        const SizedBox(height: 16),
        Text(text, textAlign: TextAlign.center),
        if (action != null) ...[
          const SizedBox(height: 16),
          Center(child: action),
        ],
      ],
    );
  }
}
