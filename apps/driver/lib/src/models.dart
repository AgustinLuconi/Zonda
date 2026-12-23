/// Datos que devuelve la API de Zonda para el chofer.
library;

class Location {
  const Location({required this.lat, required this.lon});

  final double lat;
  final double lon;

  factory Location.fromJson(Map<String, dynamic> json) => Location(
        lat: (json['lat'] as num).toDouble(),
        lon: (json['lon'] as num).toDouble(),
      );
}

class TimeWindow {
  const TimeWindow({required this.start, required this.end});

  final String start;
  final String end;

  factory TimeWindow.fromJson(Map<String, dynamic> json) =>
      TimeWindow(start: json['start'] as String, end: json['end'] as String);

  @override
  String toString() => '$start a $end';
}

enum StopStatus {
  pending,
  delivered,
  failed;

  static StopStatus parse(String value) => switch (value) {
        'delivered' => StopStatus.delivered,
        'failed' => StopStatus.failed,
        _ => StopStatus.pending,
      };

  String get label => switch (this) {
        StopStatus.pending => 'Pendiente',
        StopStatus.delivered => 'Entregado',
        StopStatus.failed => 'No entregado',
      };
}

class DriverStop {
  const DriverStop({
    required this.id,
    required this.sequence,
    required this.reference,
    required this.recipientName,
    required this.address,
    required this.location,
    required this.arrival,
    required this.timeWindow,
    required this.weightKg,
    required this.status,
    required this.note,
    required this.receivedBy,
    required this.hasPhoto,
    required this.hasSignature,
  });

  final String id;
  final int sequence;
  final String reference;
  final String recipientName;
  final String address;
  final Location location;
  final String arrival;
  final TimeWindow? timeWindow;
  final double weightKg;
  final StopStatus status;
  final String? note;
  final String? receivedBy;
  final bool hasPhoto;
  final bool hasSignature;

  bool get isDone => status != StopStatus.pending;

  /// La misma parada con otro resultado: se usa para mostrar al instante una marca hecha sin
  /// señal, antes de que el servidor la confirme.
  DriverStop withOutcome({
    required StopStatus status,
    String? note,
    String? receivedBy,
    bool hasPhoto = false,
    bool hasSignature = false,
  }) =>
      DriverStop(
        id: id,
        sequence: sequence,
        reference: reference,
        recipientName: recipientName,
        address: address,
        location: location,
        arrival: arrival,
        timeWindow: timeWindow,
        weightKg: weightKg,
        status: status,
        note: note,
        receivedBy: receivedBy,
        hasPhoto: hasPhoto,
        hasSignature: hasSignature,
      );

  factory DriverStop.fromJson(Map<String, dynamic> json) => DriverStop(
        id: json['id'] as String,
        sequence: json['sequence'] as int,
        reference: json['reference'] as String,
        recipientName: json['recipient_name'] as String,
        address: json['address'] as String,
        location: Location.fromJson(json['location'] as Map<String, dynamic>),
        arrival: json['arrival'] as String,
        timeWindow: json['time_window'] == null
            ? null
            : TimeWindow.fromJson(json['time_window'] as Map<String, dynamic>),
        weightKg: (json['weight_kg'] as num).toDouble(),
        status: StopStatus.parse(json['status'] as String),
        note: json['note'] as String?,
        receivedBy: json['received_by'] as String?,
        hasPhoto: json['has_photo'] as bool? ?? false,
        hasSignature: json['has_signature'] as bool? ?? false,
      );
}

class DriverRoute {
  const DriverRoute({
    required this.planName,
    required this.vehicleName,
    required this.depot,
    required this.depotName,
    required this.start,
    required this.end,
    required this.distanceM,
    required this.geometry,
    required this.stops,
  });

  final String planName;
  final String vehicleName;
  final Location depot;
  final String depotName;
  final String start;
  final String end;
  final int distanceM;

  /// Recorrido por calles como pares [lon, lat], si el servidor lo calculó.
  final List<Location>? geometry;
  final List<DriverStop> stops;

  int get doneCount => stops.where((s) => s.isDone).length;

  DriverRoute withStops(List<DriverStop> newStops) => DriverRoute(
        planName: planName,
        vehicleName: vehicleName,
        depot: depot,
        depotName: depotName,
        start: start,
        end: end,
        distanceM: distanceM,
        geometry: geometry,
        stops: newStops,
      );

  factory DriverRoute.fromJson(Map<String, dynamic> json) => DriverRoute(
        planName: json['plan_name'] as String,
        vehicleName: json['vehicle_name'] as String,
        depot: Location.fromJson(json['depot'] as Map<String, dynamic>),
        depotName: json['depot_name'] as String,
        start: json['start'] as String,
        end: json['end'] as String,
        distanceM: json['distance_m'] as int,
        geometry: (json['geometry'] as List<dynamic>?)
            ?.map((p) {
              final pair = p as List<dynamic>;
              return Location(
                lat: (pair[1] as num).toDouble(),
                lon: (pair[0] as num).toDouble(),
              );
            })
            .toList(),
        stops: (json['stops'] as List<dynamic>)
            .map((s) => DriverStop.fromJson(s as Map<String, dynamic>))
            .toList(),
      );
}

class DriverDay {
  const DriverDay({
    required this.serviceDate,
    required this.vehicleName,
    required this.route,
  });

  final String serviceDate;
  final String? vehicleName;
  final DriverRoute? route;

  factory DriverDay.fromJson(Map<String, dynamic> json) => DriverDay(
        serviceDate: json['service_date'] as String,
        vehicleName: json['vehicle_name'] as String?,
        route: json['route'] == null
            ? null
            : DriverRoute.fromJson(json['route'] as Map<String, dynamic>),
      );
}

class AppUser {
  const AppUser({
    required this.id,
    required this.email,
    required this.fullName,
    required this.role,
  });

  final String id;
  final String email;
  final String fullName;
  final String role;

  factory AppUser.fromJson(Map<String, dynamic> json) => AppUser(
        id: json['id'] as String,
        email: json['email'] as String,
        fullName: json['full_name'] as String,
        role: json['role'] as String,
      );
}
