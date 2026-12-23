import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../models.dart';

/// Mapa de la ruta: recorrido, depósito y paradas numeradas con el color de su estado.
class RouteMapView extends StatelessWidget {
  const RouteMapView({super.key, required this.route, this.me, this.onStopTap});

  final DriverRoute route;

  /// Última posición del teléfono, si se está compartiendo.
  final LatLng? me;
  final void Function(DriverStop stop)? onStopTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final depot = LatLng(route.depot.lat, route.depot.lon);
    final stops = [for (final s in route.stops) LatLng(s.location.lat, s.location.lon)];
    final line = route.geometry == null
        ? [depot, ...stops, depot]
        : [for (final p in route.geometry!) LatLng(p.lat, p.lon)];
    return FlutterMap(
      options: MapOptions(
        initialCameraFit: CameraFit.coordinates(
          coordinates: [depot, ...stops],
          padding: const EdgeInsets.all(40),
          maxZoom: 16,
        ),
      ),
      children: [
        TileLayer(
          urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          userAgentPackageName: 'com.zonda.zonda_chofer',
        ),
        PolylineLayer(
          polylines: [Polyline(points: line, strokeWidth: 4, color: scheme.primary)],
        ),
        MarkerLayer(
          markers: [
            Marker(
              point: depot,
              width: 32,
              height: 32,
              child: const Icon(Icons.warehouse, size: 28),
            ),
            for (final stop in route.stops)
              Marker(
                point: LatLng(stop.location.lat, stop.location.lon),
                width: 30,
                height: 30,
                child: GestureDetector(
                  onTap: onStopTap == null ? null : () => onStopTap!(stop),
                  child: CircleAvatar(
                    backgroundColor: stopColor(context, stop.status),
                    foregroundColor: Colors.white,
                    child: Text('${stop.sequence}', style: const TextStyle(fontSize: 12)),
                  ),
                ),
              ),
            if (me != null)
              Marker(
                point: me!,
                width: 22,
                height: 22,
                child: Container(
                  decoration: BoxDecoration(
                    color: Colors.blue,
                    shape: BoxShape.circle,
                    border: Border.all(color: Colors.white, width: 3),
                  ),
                ),
              ),
          ],
        ),
        const Align(
          alignment: Alignment.bottomRight,
          child: ColoredBox(
            color: Color(0xCCFFFFFF),
            child: Padding(
              padding: EdgeInsets.symmetric(horizontal: 4, vertical: 2),
              child: Text('© OpenStreetMap', style: TextStyle(fontSize: 10)),
            ),
          ),
        ),
      ],
    );
  }
}

Color stopColor(BuildContext context, StopStatus status) => switch (status) {
      StopStatus.pending => Theme.of(context).colorScheme.primary,
      StopStatus.delivered => Colors.green.shade700,
      StopStatus.failed => Theme.of(context).colorScheme.error,
    };
