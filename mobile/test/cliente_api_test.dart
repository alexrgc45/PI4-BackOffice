import 'dart:convert';

import 'package:ficha7_app/pages/services/auth_api.dart';
import 'package:ficha7_app/pages/services/cliente_api.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  setUp(() {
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
  });

  tearDown(() {
    AuthApi.currentSession = null;
  });

  test(
    'uses the authenticated API for client orders and notifications',
    () async {
      final requests = <String>[];
      final client = MockClient((request) async {
        requests.add('${request.method} ${request.url.path}');
        expect(request.headers['Authorization'], 'Bearer client-token');

        switch (request.url.path) {
          case '/api/v1/trabalhos/':
            return http.Response(
              jsonEncode([
                {
                  'id': 7,
                  'paciente_nome': 'Ana Silva',
                  'tipo_trabalho_nome': 'Coroa',
                  'estado': 'Em Prova',
                },
              ]),
              200,
              headers: {'content-type': 'application/json; charset=utf-8'},
            );
          case '/api/v1/trabalhos/7/':
            return http.Response(
              jsonEncode({
                'id': 7,
                'paciente_nome': 'Ana Silva',
                'tipo_trabalho_nome': 'Coroa',
                'estado': 'Em Prova',
              }),
              200,
              headers: {'content-type': 'application/json; charset=utf-8'},
            );
          case '/api/v1/trabalhos/7/partilhado/':
            return http.Response(
              jsonEncode({
                'notas': [
                  {
                    'id': 14,
                    'conteudo': 'A peça está pronta.',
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
          case '/api/v1/trabalhos/7/ficheiros/15/download/':
            return http.Response.bytes([1, 2, 3], 200);
          case '/api/v1/notificacoes/':
            return http.Response(
              jsonEncode([
                {
                  'id': 9,
                  'titulo': 'Atualização',
                  'conteudo': 'O trabalho avançou.',
                  'trabalho': 7,
                  'criada_em': '2026-11-26T10:00:00Z',
                },
              ]),
              200,
              headers: {'content-type': 'application/json; charset=utf-8'},
            );
          case '/api/v1/notificacoes/9/ler/':
            return http.Response(
              '{}',
              200,
              headers: {'content-type': 'application/json; charset=utf-8'},
            );
          default:
            fail('Pedido inesperado: ${request.method} ${request.url}');
        }
      });
      addTearDown(client.close);
      final api = ClienteApi(
        client: client,
        baseUri: Uri.parse('https://api.example.test/api/v1/'),
      );

      final trabalhos = await api.listarTrabalhos();
      final trabalho = await api.obterTrabalho(7);
      final conteudo = await api.obterConteudoPartilhado(7);
      final ficheiro = await api.transferirFicheiro(7, 15);
      final notificacoes = await api.listarNotificacoes();
      await api.marcarNotificacaoLida(9);

      expect(trabalhos.single.pacienteNome, 'Ana Silva');
      expect(trabalho.id, 7);
      expect(conteudo.notas.single.conteudo, 'A peça está pronta.');
      expect(conteudo.ficheiros.single.tipoMime, 'model/stl');
      expect(ficheiro, [1, 2, 3]);
      expect(notificacoes.single.trabalhoId, 7);
      expect(requests, [
        'GET /api/v1/trabalhos/',
        'GET /api/v1/trabalhos/7/',
        'GET /api/v1/trabalhos/7/partilhado/',
        'GET /api/v1/trabalhos/7/ficheiros/15/download/',
        'GET /api/v1/notificacoes/',
        'POST /api/v1/notificacoes/9/ler/',
      ]);
    },
  );

  test(
    'loads the catalog and creates a client order through the API',
    () async {
      final requests = <http.BaseRequest>[];
      final client = MockClient((request) async {
        requests.add(request);
        expect(request.headers['Authorization'], 'Bearer client-token');
        if (request.url.path == '/api/v1/cliente/catalogo/') {
          return http.Response(
            jsonEncode({
              'tipos_trabalho': [
                {'id': 5, 'nome': 'Coroa'},
              ],
              'materiais': [
                {'id': 8, 'nome': 'Zircónia'},
              ],
            }),
            200,
            headers: {'content-type': 'application/json; charset=utf-8'},
          );
        }
        expect(request.url.path, '/api/v1/cliente/pedidos/');
        expect(request.method, 'POST');
        expect(jsonDecode(request.body), {
          'paciente_nome': 'Ana Silva',
          'paciente_idade': 42,
          'paciente_sexo': 'F',
          'tipo_trabalho_id': 5,
          'natureza': 'Digital',
          'material_ids': [8],
          'dentes': [11, 21],
          'cor': null,
          'observacoes': 'Pedido prioritário',
          'data_proxima_consulta': '2026-12-10',
        });
        return http.Response(
          jsonEncode({
            'encomenda_id': 31,
            'trabalho_id': 42,
            'estado': 'pendente',
          }),
          201,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      });
      addTearDown(client.close);
      final api = ClienteApi(
        client: client,
        baseUri: Uri.parse('https://api.example.test/api/v1/'),
      );

      final catalogo = await api.obterCatalogo();
      final pedido = await api.criarPedido(
        pacienteNome: 'Ana Silva',
        pacienteIdade: 42,
        pacienteSexo: 'F',
        tipoTrabalhoId: 5,
        natureza: 'Digital',
        materialIds: [8],
        dentes: [11, 21],
        observacoes: 'Pedido prioritário',
        proximaConsulta: DateTime(2026, 12, 10),
      );

      expect(catalogo.tiposTrabalho.single.nome, 'Coroa');
      expect(catalogo.materiais.single.id, 8);
      expect(pedido.encomendaId, 31);
      expect(pedido.trabalhoId, 42);
      expect(
        requests.map((request) => '${request.method} ${request.url.path}'),
        ['GET /api/v1/cliente/catalogo/', 'POST /api/v1/cliente/pedidos/'],
      );
    },
  );
}
