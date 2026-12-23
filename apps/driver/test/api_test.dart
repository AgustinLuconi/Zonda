import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:zonda_chofer/src/api.dart';

import 'fake_server.dart';

void main() {
  test('normaliza la dirección del servidor', () {
    expect(ZondaApi.normalizeBaseUrl(' zonda.test:8000/ '), 'http://zonda.test:8000');
    expect(ZondaApi.normalizeBaseUrl('https://zonda.test//'), 'https://zonda.test');
  });

  test('entra con email y contraseña como formulario', () async {
    final server = FakeServer();
    final api = ZondaApi(baseUrl: 'http://zonda.test', client: server.client);
    final result = await api.login(' chofer@zonda.test ', 'secreta');
    expect(result.token, 'tok');
    expect(result.user.fullName, 'Juan Pérez');
    final form = Uri.splitQueryString(server.requests.single.body);
    expect(form['username'], 'chofer@zonda.test');
  });

  test('muestra el motivo que manda el servidor', () async {
    final api = ZondaApi(baseUrl: 'http://zonda.test', client: FakeServer().client);
    await expectLater(
      api.login('chofer@zonda.test', 'mal'),
      throwsA(
        isA<ApiException>()
            .having((e) => e.message, 'message', 'Email o contraseña incorrectos')
            .having((e) => e.isUnauthorized, 'isUnauthorized', true),
      ),
    );
  });

  test('no deja entrar a un usuario del despacho', () async {
    final client = MockClient(
      (_) async => http.Response(
        '{"access_token":"t","expires_in":1,"user":{"id":"a","email":"a@b.c",'
        '"full_name":"Ana","role":"dispatcher","is_active":true}}',
        200,
      ),
    );
    final api = ZondaApi(baseUrl: 'http://zonda.test', client: client);
    await expectLater(api.login('a@b.c', 'x'), throwsA(isA<ApiException>()));
  });

  test('lee el primer error de validación de FastAPI', () {
    final response = http.Response(
      '{"detail":[{"loc":["body","reason"],"msg":"Field required"}]}',
      422,
    );
    expect(ZondaApi.errorMessage(response), 'Field required');
  });

  test('avisa cuando no hay conexión', () async {
    final client = MockClient((_) async => throw http.ClientException('sin red'));
    final api = ZondaApi(baseUrl: 'http://zonda.test', client: client);
    await expectLater(
      api.myRoute('tok'),
      throwsA(isA<ApiException>().having(
        (e) => e.message,
        'message',
        contains('No se pudo conectar'),
      )),
    );
  });
}
