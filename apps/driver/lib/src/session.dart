import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'models.dart';

/// Dirección del servidor que trae la app si el chofer no carga otra.
/// En el emulador de Android, 10.0.2.2 es la computadora donde corre la API.
const defaultServerUrl = String.fromEnvironment(
  'ZONDA_API_URL',
  defaultValue: 'http://10.0.2.2:8000',
);

class SavedSession {
  const SavedSession({required this.serverUrl, this.token});

  final String serverUrl;
  final String? token;
}

/// Dónde se guardan la dirección del servidor y el token entre aperturas de la app.
abstract class SessionStore {
  Future<SavedSession> load();
  Future<void> save({required String serverUrl, required String token});
  Future<void> clearToken();
}

/// El token va al almacenamiento cifrado del teléfono; la dirección, a las preferencias.
class DeviceSessionStore implements SessionStore {
  DeviceSessionStore({FlutterSecureStorage? secure})
      : _secure = secure ?? const FlutterSecureStorage();

  final FlutterSecureStorage _secure;
  static const _urlKey = 'server_url';
  static const _tokenKey = 'token';

  @override
  Future<SavedSession> load() async {
    final prefs = await SharedPreferences.getInstance();
    return SavedSession(
      serverUrl: prefs.getString(_urlKey) ?? defaultServerUrl,
      token: await _secure.read(key: _tokenKey),
    );
  }

  @override
  Future<void> save({required String serverUrl, required String token}) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_urlKey, serverUrl);
    await _secure.write(key: _tokenKey, value: token);
  }

  @override
  Future<void> clearToken() => _secure.delete(key: _tokenKey);
}

class MemorySessionStore implements SessionStore {
  MemorySessionStore({this.serverUrl = defaultServerUrl, this.token});

  String serverUrl;
  String? token;

  @override
  Future<SavedSession> load() async => SavedSession(serverUrl: serverUrl, token: token);

  @override
  Future<void> save({required String serverUrl, required String token}) async {
    this.serverUrl = serverUrl;
    this.token = token;
  }

  @override
  Future<void> clearToken() async => token = null;
}

typedef ApiFactory = ZondaApi Function(String serverUrl);

enum SessionStatus { loading, signedOut, signedIn }

/// Estado de la sesión del chofer: con qué servidor habla y si entró.
class AppSession extends ChangeNotifier {
  AppSession({required this.store, required this.apiFactory});

  final SessionStore store;
  final ApiFactory apiFactory;

  SessionStatus status = SessionStatus.loading;
  String serverUrl = defaultServerUrl;
  String? token;
  AppUser? user;
  late ZondaApi api = apiFactory(serverUrl);

  /// Al abrir la app: si hay un token guardado y sigue sirviendo, entra directo.
  Future<void> restore() async {
    final saved = await store.load();
    serverUrl = saved.serverUrl;
    api = apiFactory(serverUrl);
    final savedToken = saved.token;
    if (savedToken != null) {
      try {
        final me = await api.me(savedToken);
        if (me.role == 'driver') {
          token = savedToken;
          user = me;
          status = SessionStatus.signedIn;
          notifyListeners();
          return;
        }
      } on ApiException catch (e) {
        if (!e.isUnauthorized) {
          // Sin señal: se queda con el token y vuelve a probar en la pantalla de la ruta.
          token = savedToken;
          status = SessionStatus.signedIn;
          notifyListeners();
          return;
        }
      }
      await store.clearToken();
    }
    status = SessionStatus.signedOut;
    notifyListeners();
  }

  Future<void> signIn({
    required String serverUrl,
    required String email,
    required String password,
  }) async {
    final url = ZondaApi.normalizeBaseUrl(serverUrl);
    final candidate = apiFactory(url);
    final result = await candidate.login(email, password);
    await store.save(serverUrl: url, token: result.token);
    this.serverUrl = url;
    api = candidate;
    token = result.token;
    user = result.user;
    status = SessionStatus.signedIn;
    notifyListeners();
  }

  Future<void> signOut() async {
    await store.clearToken();
    token = null;
    user = null;
    status = SessionStatus.signedOut;
    notifyListeners();
  }
}
