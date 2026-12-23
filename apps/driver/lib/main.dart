import 'package:material_ui/material_ui.dart';

import 'src/api.dart';
import 'src/app.dart';
import 'src/services.dart';
import 'src/session.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final session = AppSession(
    store: DeviceSessionStore(),
    apiFactory: (url) => ZondaApi(baseUrl: url),
  );
  runApp(ZondaDriverApp(session: session, services: DriverServices()));
}
