import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../models.dart';
import '../session.dart';

/// La ruta confirmada del día: resumen arriba y las paradas en orden.
class RouteScreen extends StatefulWidget {
  const RouteScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<RouteScreen> createState() => _RouteScreenState();
}

class _RouteScreenState extends State<RouteScreen> {
  DriverDay? _day;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final token = widget.session.token;
    if (token == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final day = await widget.session.api.myRoute(token);
      if (mounted) setState(() => _day = day);
    } on ApiException catch (e) {
      if (e.isUnauthorized) {
        await widget.session.signOut();
        return;
      }
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final name = widget.session.user?.fullName;
    return Scaffold(
      appBar: AppBar(
        title: Text(name == null ? 'Mi ruta' : 'Hola, ${name.split(' ').first}'),
        actions: [
          IconButton(
            tooltip: 'Actualizar',
            icon: const Icon(Icons.refresh),
            onPressed: _loading ? null : _load,
          ),
          IconButton(
            tooltip: 'Salir',
            icon: const Icon(Icons.logout),
            onPressed: widget.session.signOut,
          ),
        ],
      ),
      body: RefreshIndicator(onRefresh: _load, child: _body(context)),
    );
  }

  Widget _body(BuildContext context) {
    final day = _day;
    if (day == null) {
      if (_loading) return const Center(child: CircularProgressIndicator());
      return _Message(
        icon: Icons.cloud_off,
        text: _error ?? 'No se pudo cargar la ruta.',
        action: FilledButton(onPressed: _load, child: const Text('Probar de nuevo')),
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
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.only(bottom: 24),
      children: [
        if (_error != null)
          MaterialBanner(
            content: Text(_error!),
            actions: [TextButton(onPressed: _load, child: const Text('Reintentar'))],
          ),
        _RouteSummary(route: route),
        const Divider(height: 1),
        for (final stop in route.stops) _StopTile(stop: stop),
      ],
    );
  }
}

class _RouteSummary extends StatelessWidget {
  const _RouteSummary({required this.route});

  final DriverRoute route;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final km = (route.distanceM / 1000).toStringAsFixed(1);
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
        ],
      ),
    );
  }
}

class _StopTile extends StatelessWidget {
  const _StopTile({required this.stop});

  final DriverStop stop;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final color = switch (stop.status) {
      StopStatus.pending => scheme.primary,
      StopStatus.delivered => Colors.green.shade700,
      StopStatus.failed => scheme.error,
    };
    final details = <String>[
      'Llegada ${stop.arrival}',
      if (stop.timeWindow != null) 'recibe de ${stop.timeWindow}',
      stop.status.label,
      if (stop.status == StopStatus.failed && stop.note != null) stop.note!,
    ];
    return ListTile(
      key: Key('stop-${stop.id}'),
      leading: CircleAvatar(
        backgroundColor: color,
        foregroundColor: Colors.white,
        child: Text('${stop.sequence}'),
      ),
      title: Text(stop.recipientName),
      subtitle: Text('${stop.address}\n${details.join(' · ')}'),
      isThreeLine: true,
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
