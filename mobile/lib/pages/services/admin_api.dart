import 'dart:async';
import 'dart:convert';

import 'package:ficha7_app/pages/services/api_config.dart';
import 'package:ficha7_app/pages/services/auth_api.dart';
import 'package:ficha7_app/pages/services/cliente_api.dart';
import 'package:http/http.dart' as http;

class AdminTrabalho {
  const AdminTrabalho({
    required this.id,
    required this.cliente,
    required this.paciente,
    required this.tipo,
    required this.natureza,
    required this.estado,
    required this.dataLimite,
    required this.dataConsulta,
  });

  final int id;
  final String cliente;
  final String paciente;
  final String tipo;
  final String natureza;
  final String estado;
  final DateTime? dataLimite;
  final DateTime? dataConsulta;

  factory AdminTrabalho.fromJson(Map<String, dynamic> json) {
    final id = _asInt(json['id']);
    if (id == null) {
      throw const AuthApiException('A API devolveu um trabalho inválido.');
    }
    return AdminTrabalho(
      id: id,
      cliente: _asString(json['cliente_nome']) ?? 'Cliente',
      paciente: _asString(json['paciente_nome']) ?? 'Paciente sem nome',
      tipo: _asString(json['tipo_trabalho_nome']) ?? 'Trabalho',
      natureza: _asString(json['natureza']) ?? '',
      estado: _asString(json['estado']) ?? 'Desconhecido',
      dataLimite: _asDate(json['data_limite']),
      dataConsulta: _asDate(json['data_proxima_consulta']),
    );
  }
}

class AdminPerfil {
  const AdminPerfil({required this.nome, required this.email});

  final String nome;
  final String email;

  factory AdminPerfil.fromJson(Map<String, dynamic> json) {
    final nome = json['nome'];
    final email = json['email'];
    if (nome is! String || email is! String) {
      throw const AuthApiException('A API devolveu um perfil inválido.');
    }
    return AdminPerfil(nome: nome, email: email);
  }
}

class AdminReferencia {
  const AdminReferencia({required this.id, required this.nome});

  final int id;
  final String nome;

  factory AdminReferencia.fromJson(Map<String, dynamic> json) {
    final id = _asInt(json['id']);
    final nome = _asString(json['nome']);
    if (id == null || nome == null) {
      throw const AuthApiException('A API devolveu uma opção inválida.');
    }
    return AdminReferencia(id: id, nome: nome);
  }
}

int? _asInt(Object? value) {
  if (value is int) return value;
  if (value is String) return int.tryParse(value);
  return null;
}

String? _asString(Object? value) {
  if (value is! String || value.trim().isEmpty) return null;
  return value;
}

DateTime? _asDate(Object? value) {
  if (value is! String || value.isEmpty) return null;
  return DateTime.tryParse(value);
}

class AdminApi {
  AdminApi({http.Client? client, Uri? baseUri})
    : _client = client ?? http.Client(),
      _baseUri = baseUri ?? ApiConfig.baseUri;

  static final AdminApi instance = AdminApi();
  static const _requestTimeout = Duration(seconds: 15);

  final http.Client _client;
  final Uri _baseUri;

  Future<List<AdminTrabalho>> listarTrabalhos() async {
    final items = await _getList('trabalhos/');
    return items.map(AdminTrabalho.fromJson).toList();
  }

  Future<AdminTrabalho> obterTrabalho(int id) async {
    return AdminTrabalho.fromJson(await _getObject('trabalhos/$id/'));
  }

  Future<List<Notificacao>> listarNotificacoes() async {
    final items = await _getList('notificacoes/');
    return items.map(Notificacao.fromJson).toList();
  }

  Future<void> marcarNotificacaoLida(int id) async {
    await _send(
      _client.post(_endpoint('notificacoes/$id/ler/'), headers: _headers),
    );
  }

  Future<AdminPerfil> obterPerfil() async {
    return AdminPerfil.fromJson(await _getObject('admin/perfil/'));
  }

  Future<AdminPerfil> atualizarPerfil({
    required String nome,
    required String email,
  }) async {
    return AdminPerfil.fromJson(
      await _sendObject(
        _client.patch(
          _endpoint('admin/perfil/'),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode({'nome': nome, 'email': email}),
        ),
      ),
    );
  }

  Future<List<AdminReferencia>> listarClientes() async {
    final items = await _getList('clientes/');
    return items.map(AdminReferencia.fromJson).toList();
  }

  Future<List<AdminReferencia>> listarColaboradores() async {
    final items = await _getList('colaboradores/');
    return items.map(AdminReferencia.fromJson).toList();
  }

  Future<List<AdminReferencia>> listarTiposTrabalho() async {
    final items = await _getList('tipos-trabalho/');
    return items
        .where((item) => item['ativo'] != false)
        .map(AdminReferencia.fromJson)
        .toList();
  }

  Future<Map<String, dynamic>> criarTrabalho({
    required int clienteId,
    required String pacienteNome,
    required int? idade,
    required String sexo,
    required String tipoTrabalho,
    required String natureza,
    required List<String> materiais,
    required List<int> dentes,
    DateTime? dataConsulta,
    String? notas,
    String? cor,
  }) {
    return _sendObject(
      _client.post(
        _endpoint('trabalhos/criar/'),
        headers: {..._headers, 'Content-Type': 'application/json'},
        body: jsonEncode({
          'client_id': clienteId,
          'patient_name': pacienteNome,
          'patient_age': idade,
          'patient_sex': sexo,
          'work_type': tipoTrabalho,
          'nature': natureza,
          'materials': materiais,
          'tooth_numbers': dentes,
          'consultation_date': dataConsulta?.toIso8601String().split('T').first,
          'notes': notas ?? '',
          'shade': cor ?? '',
        }),
      ),
    );
  }

  Uri _endpoint(String path) => _baseUri.resolve(path);

  Map<String, String> get _headers {
    final session = AuthApi.currentSession;
    if (session == null) {
      throw const AuthApiException(
        'Sessão terminada. Inicia sessão novamente.',
      );
    }
    return {
      'Authorization': 'Bearer ${session.accessToken}',
      'Accept': 'application/json',
    };
  }

  Future<Map<String, dynamic>> _getObject(String path) {
    return _sendObject(_client.get(_endpoint(path), headers: _headers));
  }

  Future<List<Map<String, dynamic>>> _getList(String path) async {
    final results = <Map<String, dynamic>>[];
    final visited = <Uri>{};
    var uri = _endpoint(path);
    while (true) {
      if (!visited.add(uri)) {
        throw const AuthApiException('A API devolveu uma paginação inválida.');
      }
      final response = await _send(_client.get(uri, headers: _headers));
      final decoded = _decode(response);
      final List<dynamic> items;
      if (decoded is List) {
        items = decoded;
      } else if (decoded is Map<String, dynamic> &&
          decoded['results'] is List) {
        items = decoded['results'];
      } else {
        throw const AuthApiException('A API devolveu uma lista inválida.');
      }
      for (final item in items) {
        if (item is! Map<String, dynamic>) {
          throw const AuthApiException('A API devolveu uma lista inválida.');
        }
        results.add(item);
      }

      if (decoded is! Map<String, dynamic> ||
          decoded['next'] is! String ||
          (decoded['next'] as String).isEmpty) {
        return results;
      }
      final nextUri = uri.resolve(decoded['next'] as String);
      if (nextUri.scheme != _baseUri.scheme ||
          nextUri.host != _baseUri.host ||
          nextUri.port != _baseUri.port ||
          !nextUri.path.startsWith(_baseUri.path)) {
        throw const AuthApiException('A API devolveu uma paginação inválida.');
      }
      uri = nextUri;
    }
  }

  Future<Map<String, dynamic>> _sendObject(
    Future<http.Response> request,
  ) async {
    final decoded = _decode(await _send(request));
    if (decoded is! Map<String, dynamic>) {
      throw const AuthApiException('A API devolveu uma resposta inválida.');
    }
    return decoded;
  }

  Future<http.Response> _send(Future<http.Response> request) async {
    try {
      return await request.timeout(_requestTimeout);
    } on TimeoutException {
      throw const AuthApiException('A ligação à API excedeu o tempo limite.');
    } on http.ClientException {
      throw const AuthApiException(
        'Não foi possível contactar a API. Confirma se o backend está ativo.',
      );
    }
  }

  Object? _decode(http.Response response) {
    final Object? body;
    try {
      body = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      throw const AuthApiException('A API devolveu uma resposta inválida.');
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw AuthApiException(_mensagemErroApi(body, response.statusCode));
    }
    return body;
  }
}

String _mensagemErroApi(Object? body, int statusCode) {
  if (body is Map<String, dynamic>) {
    final detail = body['detail'];
    if (detail is String && detail.isNotEmpty) return detail;

    final errors = body.entries
        .map((entry) {
          final message = _descricaoErro(entry.value);
          return message.isEmpty ? '' : '${entry.key}: $message';
        })
        .where((message) => message.isNotEmpty)
        .join('; ');
    if (errors.isNotEmpty) return errors;
  }
  return 'A API recusou o pedido ($statusCode).';
}

String _descricaoErro(Object? error) {
  if (error is String) return error;
  if (error is List) {
    return error
        .map(_descricaoErro)
        .where((item) => item.isNotEmpty)
        .join(', ');
  }
  if (error is Map) {
    return error.entries
        .map((entry) => '${entry.key}: ${_descricaoErro(entry.value)}')
        .where((item) => !item.endsWith(': '))
        .join(', ');
  }
  return error?.toString() ?? '';
}
