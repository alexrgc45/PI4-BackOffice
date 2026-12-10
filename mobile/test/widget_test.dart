// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:ficha7_app/main.dart';
import 'package:ficha7_app/pages/app_route.dart';
import 'package:ficha7_app/pages/cliente/detalhe_pedido.dart';
import 'package:ficha7_app/pages/cliente/pagina_principal.dart';
import 'package:ficha7_app/pages/screens/home_admin.dart';
import 'package:ficha7_app/pages/screens/login_screen.dart';
import 'package:ficha7_app/pages/services/auth_api.dart';
import 'package:ficha7_app/pages/services/cliente_api.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  testWidgets('Shows the institutional landing page', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MyApp());

    expect(find.text('RECEÇÃO DIGITAL'), findsOneWidget);
  });

  testWidgets('Navigates to login when tapping the sign-in button', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(const MyApp());
    await tester.ensureVisible(find.text('Iniciar sessão'));
    await tester.tap(find.text('Iniciar sessão'));
    await tester.pumpAndSettle();

    expect(find.text('Bem-vindo de volta'), findsOneWidget);
  });

  testWidgets('Signs in with the API and opens the administrator page', (
    WidgetTester tester,
  ) async {
    final client = MockClient((request) async {
      if (request.url.path == '/api/v1/auth/token/') {
        return http.Response(
          jsonEncode({'access': 'access-token', 'refresh': 'refresh-token'}),
          200,
        );
      }
      return http.Response(
        jsonEncode({
          'id': 42,
          'email': 'admin@example.com',
          'perfil': 'administrador',
          'permissoes': <String>[],
        }),
        200,
      );
    });
    addTearDown(client.close);
    addTearDown(() => AuthApi.currentSession = null);

    await tester.pumpWidget(
      MaterialApp(
        home: LoginScreen(
          authApi: AuthApi(
            client: client,
            baseUri: Uri.parse('https://api.example.test/api/v1/'),
          ),
        ),
        routes: {AppRoutes.adminPath: (_) => const HomeAdminPage()},
      ),
    );
    await tester.enterText(
      find.byKey(const ValueKey('login-email')),
      'admin@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('login-password')),
      'secret',
    );
    await tester.ensureVisible(find.text('Aceder ao sistema'));
    await tester.tap(find.text('Aceder ao sistema'));
    await tester.pumpAndSettle();

    expect(find.byType(HomeAdminPage), findsOneWidget);
    expect(AuthApi.currentSession?.user.email, 'admin@example.com');
  });

  testWidgets('Signs in with the API and opens the client portal', (
    WidgetTester tester,
  ) async {
    final client = MockClient((request) async {
      if (request.url.path == '/api/v1/auth/token/') {
        return http.Response(
          jsonEncode({'access': 'access-token', 'refresh': 'refresh-token'}),
          200,
        );
      }
      return http.Response(
        jsonEncode({
          'id': 43,
          'email': 'cliente@example.com',
          'perfil': 'cliente',
          'permissoes': <String>[],
        }),
        200,
      );
    });
    addTearDown(client.close);
    addTearDown(() => AuthApi.currentSession = null);

    await tester.pumpWidget(
      MaterialApp(
        home: LoginScreen(
          authApi: AuthApi(
            client: client,
            baseUri: Uri.parse('https://api.example.test/api/v1/'),
          ),
        ),
        routes: {AppRoutes.clientPath: (_) => const PortalClinicaPage()},
      ),
    );
    await tester.tap(find.text('Cliente'));
    await tester.pump();
    await tester.enterText(
      find.byKey(const ValueKey('login-email')),
      'cliente@example.com',
    );
    await tester.enterText(
      find.byKey(const ValueKey('login-password')),
      'secret',
    );
    await tester.ensureVisible(find.text('Aceder ao sistema'));
    await tester.tap(find.text('Aceder ao sistema'));
    await tester.pumpAndSettle();

    expect(find.byType(PortalClinicaPage), findsOneWidget);
    expect(find.text('PORTAL DA CLÍNICA'), findsOneWidget);
    expect(
      find.byWidgetPredicate(
        (widget) =>
            widget is Image &&
            widget.image is AssetImage &&
            (widget.image as AssetImage).assetName ==
                'assets/images/LOGOTIPO PRÓTESE DENTÁRIA ICONE SEM FUNDO.png',
      ),
      findsOneWidget,
    );
    expect(find.textContaining('este perfil ainda não tem'), findsNothing);
  });

  testWidgets('Shows notes and files shared with the client', (
    WidgetTester tester,
  ) async {
    AuthApi.currentSession = const AuthSession(
      accessToken: 'client-token',
      refreshToken: 'refresh-token',
      user: AuthenticatedUser(
        id: 12,
        email: 'cliente@example.com',
        profile: 'cliente',
        permissions: [],
      ),
    );
    addTearDown(() => AuthApi.currentSession = null);

    final client = MockClient((request) async {
      expect(request.headers['Authorization'], 'Bearer client-token');
      if (request.url.path == '/api/v1/trabalhos/7/') {
        return http.Response(
          jsonEncode({
            'id': 7,
            'paciente_nome': 'Ana Silva',
            'tipo_trabalho_nome': 'Coroa',
            'estado': 'Em Prova',
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/trabalhos/7/partilhado/') {
        return http.Response(
          jsonEncode({
            'notas': [
              {
                'id': 14,
                'conteudo': 'A peça está pronta para levantamento.',
                'autor': 'clinica@example.com',
                'criada_em': '2026-11-26T10:00:00Z',
              },
            ],
            'ficheiros': [
              {
                'id': 15,
                'nome': 'scan.stl',
                'categoria': 'documento',
                'tipo_mime': 'model/stl',
                'tamanho_bytes': 120,
                'autor': 'clinica@example.com',
                'enviado_em': '2026-11-26T10:00:00Z',
              },
            ],
          }),
          200,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }
      fail('Pedido inesperado: ${request.method} ${request.url}');
    });
    addTearDown(client.close);

    await tester.pumpWidget(
      MaterialApp(
        home: DetalhePedidoPage(
          trabalhoId: 7,
          clienteApi: ClienteApi(
            client: client,
            baseUri: Uri.parse('https://api.example.test/api/v1/'),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.drag(find.byType(ListView), const Offset(0, -1600));
    await tester.pumpAndSettle();

    expect(find.text('Notas e ficheiros partilhados'), findsOneWidget);
    expect(find.text('A peça está pronta para levantamento.'), findsOneWidget);
    expect(find.text('scan.stl'), findsOneWidget);
    expect(find.text('Guardar'), findsOneWidget);
  });
}
