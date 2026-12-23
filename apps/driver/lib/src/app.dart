import 'package:material_ui/material_ui.dart';

import 'screens/login_screen.dart';
import 'screens/route_screen.dart';
import 'services.dart';
import 'session.dart';

class ZondaDriverApp extends StatefulWidget {
  const ZondaDriverApp({super.key, required this.session, required this.services});

  final AppSession session;
  final DriverServices services;

  @override
  State<ZondaDriverApp> createState() => _ZondaDriverAppState();
}

class _ZondaDriverAppState extends State<ZondaDriverApp> {
  @override
  void initState() {
    super.initState();
    if (widget.session.status == SessionStatus.loading) widget.session.restore();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Zonda chofer',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFB45309)),
        useMaterial3: true,
      ),
      home: ListenableBuilder(
        listenable: widget.session,
        builder: (context, _) => switch (widget.session.status) {
          SessionStatus.loading =>
            const Scaffold(body: Center(child: CircularProgressIndicator())),
          SessionStatus.signedOut => LoginScreen(session: widget.session),
          SessionStatus.signedIn => RouteScreen(session: widget.session, services: widget.services),
        },
      ),
    );
  }
}
