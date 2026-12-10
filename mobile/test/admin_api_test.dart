import 'dart:convert';

import 'package:ficha7_app/pages/services/admin_api.dart';
import 'package:ficha7_app/pages/services/auth_api.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  setUp(() {
    AuthApi.currentSession = const AuthSession(
      accessToken: 'admin-token',
      refreshToken: 'refresh-token',
      user: AuthenticatedUser(
        id: 1,
        email: 'admin@example.com',
        profile: 'administrador',
        permissions: [],
      ),
    );
  });

  tearDown(() {
    AuthApi.currentSession = null;
  });

  test('loads all pages from the authenticated admin API', () async {
    final requests = <Uri>[];
    final client = MockClient((request) async {
      requests.add(request.url);
      expect(request.headers['Authorization'], 'Bearer admin-token');
      if (request.url.query.isEmpty) {
        return http.Response(
          jsonEncode({
            'results': [
              {'id': 12, 'paciente_nome': 'Ana', 'estado': 'Em prova'},
            ],
            'next': 'https://api.example.test/api/v1/trabalhos/?page=2',
          }),
          200,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }
      return http.Response(
        jsonEncode({
          'results': [
            {'id': 13, 'paciente_nome': 'Rui', 'estado': 'Concluído'},
          ],
          'next': null,
        }),
        200,
        headers: {'content-type': 'application/json; charset=utf-8'},
      );
    });
    addTearDown(client.close);
    final api = AdminApi(
      client: client,
      baseUri: Uri.parse('https://api.example.test/api/v1/'),
    );

    final trabalhos = await api.listarTrabalhos();

    expect(trabalhos.map((item) => item.id), [12, 13]);
    expect(requests, [
      Uri.parse('https://api.example.test/api/v1/trabalhos/'),
      Uri.parse('https://api.example.test/api/v1/trabalhos/?page=2'),
    ]);
  });

  test('rejects pagination links to a different host', () async {
    final client = MockClient((request) async {
      return http.Response(
        jsonEncode({
          'results': <Object>[],
          'next': 'https://other.example.test/api/v1/trabalhos/?page=2',
        }),
        200,
        headers: {'content-type': 'application/json; charset=utf-8'},
      );
    });
    addTearDown(client.close);
    final api = AdminApi(
      client: client,
      baseUri: Uri.parse('https://api.example.test/api/v1/'),
    );

    await expectLater(api.listarTrabalhos(), throwsA(isA<AuthApiException>()));
  });
}
