import 'package:url_launcher/url_launcher.dart';

import 'location.dart';
import 'outbox.dart';
import 'screens/deliver_screen.dart';

typedef UrlOpener = Future<bool> Function(Uri url);

Future<bool> openExternally(Uri url) => launchUrl(url, mode: LaunchMode.externalApplication);

/// Lo que la app usa del teléfono. En las pruebas se reemplaza todo por versiones de mentira.
class DriverServices {
  DriverServices({
    LocalStore? store,
    LocationSource? location,
    this.takePhoto = takePhotoWithCamera,
    this.openUrl = openExternally,
    this.showMap = true,
  })  : store = store ?? FileLocalStore(),
        location = location ?? DeviceLocationSource();

  final LocalStore store;
  final LocationSource location;
  final PhotoTaker takePhoto;
  final UrlOpener openUrl;

  /// El mapa baja teselas de internet; en las pruebas se apaga.
  final bool showMap;
}

Uri googleMapsUrl(double lat, double lon) => Uri.https('www.google.com', '/maps/dir/', {
      'api': '1',
      'destination': '$lat,$lon',
      'travelmode': 'driving',
    });

Uri wazeUrl(double lat, double lon) =>
    Uri.https('waze.com', '/ul', {'ll': '$lat,$lon', 'navigate': 'yes'});
