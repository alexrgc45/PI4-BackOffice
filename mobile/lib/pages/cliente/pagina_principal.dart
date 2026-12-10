import 'package:material_ui/material_ui.dart';

import '../route_names.dart';
import '../services/auth_api.dart';
import '../services/cliente_api.dart';
import 'cliente_widgets.dart';
import '../screens/perfil.dart';
import '../theme/app_colors.dart';

class PortalClinicaPage extends StatefulWidget {
  const PortalClinicaPage({super.key, this.clienteApi});

  final ClienteApi? clienteApi;

  @override
  State<PortalClinicaPage> createState() => _PortalClinicaPageState();
}

class _PortalClinicaPageState extends State<PortalClinicaPage> {
  late final ClienteApi _api = widget.clienteApi ?? ClienteApi.instance;
  int _currentIndex = 0;
  bool _aCarregar = true;
  String? _erro;
  PerfilCliente? _perfil;
  List<Trabalho> _trabalhos = const [];
  List<Notificacao> _notificacoes = const [];

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  Future<void> _carregar() async {
    setState(() {
      _aCarregar = true;
      _erro = null;
    });
    try {
      final values = await Future.wait([
        _api.obterPerfil(),
        _api.listarTrabalhos(),
        _api.listarNotificacoes(),
      ]);
      if (!mounted) return;
      setState(() {
        _perfil = values[0] as PerfilCliente;
        _trabalhos = values[1] as List<Trabalho>;
        _notificacoes = values[2] as List<Notificacao>;
      });
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _erro = error.message);
    } finally {
      if (mounted) setState(() => _aCarregar = false);
    }
  }

  List<Trabalho> get _trabalhosAtivos =>
      _trabalhos.where((trabalho) => !_estadoFinal(trabalho.estado)).toList();

  int get _notificacoesPorLer =>
      _notificacoes.where((notificacao) => !notificacao.lida).length;

  String get _nomeCliente =>
      _perfil?.nome ??
      AuthApi.currentSession?.user.name ??
      AuthApi.currentSession?.user.email ??
      'Cliente';

  static bool _estadoFinal(String estado) {
    final normalized = estado.toLowerCase();
    return normalized.contains('conclu') || normalized.contains('cancel');
  }

  void _abrirPerfil() {
    final perfil = _perfil;
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PerfilScreen(
          nome: perfil?.nome ?? _nomeCliente,
          roleBadge: 'CLIENTE',
          subtitulo: 'Portal da clínica',
          email: perfil?.email ?? AuthApi.currentSession?.user.email ?? '',
          contacto: perfil?.telefone ?? '—',
          identificador: perfil?.nif ?? '—',
          iniciais: _iniciais(_nomeCliente),
          corTema: AppColors.cyanAccent,
        ),
      ),
    );
  }

  static String _iniciais(String nome) {
    final parts = nome
        .trim()
        .split(RegExp(r'\s+'))
        .where((part) => part.isNotEmpty);
    return parts.take(2).map((part) => part[0]).join().toUpperCase();
  }

  void _abrirRotaCliente(String routeName) {
    Navigator.of(context).pushNamed(routeName);
  }

  void _terminarSessao() {
    AuthApi.currentSession = null;
    Navigator.of(context)
        .pushNamedAndRemoveUntil(AppRouteNames.loginPath, (route) => false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.portalBgDark,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _carregar,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Cabeçalho académico / contexto
                const Center(
                  child: Text(
                    'ESTGV • TECNOLOGIAS E DESIGN DE MULTIMÉDIA — PI4',
                    style: TextStyle(
                      color: AppColors.portalTextMuted,
                      fontSize: 10,
                      letterSpacing: 1.2,
                    ),
                  ),
                ),
                const SizedBox(height: 14),

                // Top bar: Logo + Badge role + Sino + Logout
                Row(
                  children: [
                    Container(
                      width: 40,
                      height: 40,
                      decoration: BoxDecoration(
                        color: AppColors.portalSurfaceDark,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.portalBorderSubtle),
                      ),
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(9),
                        child: Padding(
                          padding: const EdgeInsets.all(4),
                          child: Image.asset(
                            'assets/images/LOGOTIPO PRÓTESE DENTÁRIA ICONE SEM FUNDO.png',
                            fit: BoxFit.contain,
                          ),
                        ),
                      ),
                    ),
                    const Spacer(),
                    Flexible(
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.portalRoleBackground,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: AppColors.portalCyan.withValues(alpha: 0.4),
                          ),
                        ),
                        child: const Text(
                          'MÉDICA DENTISTA',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: AppColors.portalCyan,
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            letterSpacing: 0.6,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    _IconActionButton(
                      icon: Icons.notifications_none,
                      showDot: _notificacoesPorLer > 0,
                      onTap: () => _abrirRotaCliente(
                        AppRouteNames.clientNotificacoesPath,
                      ),
                    ),
                    const SizedBox(width: 8),
                    _IconActionButton(
                      icon: Icons.logout,
                      onTap: _terminarSessao,
                    ),
                  ],
                ),
                const SizedBox(height: 14),

                // Barra de sessão autorizada
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 10,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.portalSurfaceDark,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppColors.portalBorderFaint),
                  ),
                  child: Row(
                    children: [
                      const Icon(
                        Icons.lock_outline,
                        size: 15,
                        color: AppColors.portalTextMuted,
                      ),
                      const SizedBox(width: 8),
                      const Text(
                        'Sessão autorizada',
                        style: TextStyle(
                          color: AppColors.portalTextMuted,
                          fontSize: 12,
                        ),
                      ),
                      const Spacer(),
                      Text(
                        _nomeCliente,
                        style: const TextStyle(
                          color: AppColors.portalTextPrimary,
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 22),

                // Saudação + Avatar iniciais
                Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'PORTAL DA CLÍNICA',
                            style: TextStyle(
                              color: AppColors.portalGold,
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 1.4,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'Bem-vinda, $_nomeCliente',
                            style: const TextStyle(
                              color: AppColors.portalTextPrimary,
                              fontSize: 28,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 4),
                          const Text(
                            'Acompanhe a produção sem telefonemas.',
                            style: TextStyle(
                              color: AppColors.portalTextMuted,
                              fontSize: 13,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 12),
                    Container(
                      width: 48,
                      height: 48,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: AppColors.portalAvatarBackground,
                        border: Border.all(
                          color: AppColors.portalGold.withValues(alpha: 0.5),
                        ),
                      ),
                      alignment: Alignment.center,
                      child: Text(
                        _iniciais(_nomeCliente),
                        style: TextStyle(
                          color: AppColors.portalGold,
                          fontWeight: FontWeight.bold,
                          fontSize: 15,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),

                // Card principal: Pedidos em processamento + Botão Novo pedido
                Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    color: AppColors.portalCardDark,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: AppColors.portalBorderSubtle),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'PEDIDOS EM PROCESSAMENTO',
                              style: TextStyle(
                                color: AppColors.portalGold,
                                fontSize: 11,
                                fontWeight: FontWeight.w700,
                                letterSpacing: 1.1,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Text(
                              _aCarregar ? '…' : '${_trabalhosAtivos.length}',
                              style: const TextStyle(
                                color: AppColors.portalGold,
                                fontSize: 42,
                                fontWeight: FontWeight.bold,
                                height: 1.0,
                              ),
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'Modo simplificado para acompanhamento',
                              style: TextStyle(
                                color: AppColors.portalTextMuted,
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 14),
                      InkWell(
                        onTap: () => _abrirRotaCliente(
                          AppRouteNames.clientNovoPedidoPath,
                        ),
                        borderRadius: BorderRadius.circular(16),
                        child: Container(
                          width: 104,
                          height: 104,
                          decoration: BoxDecoration(
                            color: AppColors.portalGold,
                            borderRadius: BorderRadius.circular(16),
                          ),
                          child: const Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(
                                Icons.add,
                                color: AppColors.portalTextOnAccent,
                                size: 26,
                              ),
                              SizedBox(height: 6),
                              Text(
                                'Novo pedido',
                                style: TextStyle(
                                  color: AppColors.portalTextOnAccent,
                                  fontWeight: FontWeight.w700,
                                  fontSize: 12,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),

                // Secção: Pedidos ativos
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Pedidos ativos',
                      style: TextStyle(
                        color: AppColors.portalTextPrimary,
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    TextButton(
                      onPressed: () =>
                          _abrirRotaCliente(AppRouteNames.clientPedidosPath),
                      child: const Text(
                        'Ver todos',
                        style: TextStyle(
                          color: AppColors.portalGold,
                          fontSize: 13,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),

                if (_erro != null)
                  _ErroResumo(mensagem: _erro!, onTentar: _carregar)
                else if (_aCarregar)
                  const Center(
                    child: CircularProgressIndicator(
                      color: AppColors.portalGold,
                    ),
                  )
                else if (_trabalhosAtivos.isEmpty)
                  const Text(
                    'Não existem pedidos em produção.',
                    style: TextStyle(color: AppColors.portalTextMuted),
                  )
                else
                  for (final trabalho in _trabalhosAtivos.take(2)) ...[
                    _PedidoAtivoCard(
                      codigoTipo:
                          '#${trabalho.id} • ${trabalho.natureza ?? '—'}',
                      paciente: trabalho.pacienteNome,
                      trabalho: trabalho.tipoTrabalhoNome,
                      estado: trabalho.estado.toUpperCase(),
                      icon: Icons.view_in_ar_outlined,
                      onTap: () => Navigator.of(context).pushNamed(
                        AppRouteNames.clientPedidoDetalhePath,
                        arguments: trabalho.id,
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],
                const SizedBox(height: 24),

                // Secção: Atualizações recentes
                const Text(
                  'Atualizações recentes',
                  style: TextStyle(
                    color: AppColors.portalTextPrimary,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),

                if (_erro != null)
                  _ErroResumo(mensagem: _erro!, onTentar: _carregar)
                else if (_aCarregar)
                  const LinearProgressIndicator(color: AppColors.portalGold)
                else if (_notificacoes.isEmpty)
                  const Text(
                    'Não existem atualizações recentes.',
                    style: TextStyle(color: AppColors.portalTextMuted),
                  )
                else
                  for (final notificacao in _notificacoes.take(2)) ...[
                    _AtualizacaoItem(
                      icon: Icons.notifications_outlined,
                      titulo: notificacao.titulo,
                      descricao: notificacao.conteudo,
                      tempo: formatarDataHora(notificacao.criadaEm),
                      naoLida: !notificacao.lida,
                    ),
                    if (notificacao != _notificacoes.take(2).last)
                      const Divider(
                        color: AppColors.portalBorderLight,
                        height: 24,
                      ),
                  ],
              ],
            ),
          ),
        ),
      ),

      // Barra inferior limpa com 5 itens alinhados na mesma linha
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _currentIndex,
        onTap: (index) {
          switch (index) {
            case 0:
              setState(() => _currentIndex = 0);
            case 1:
              _abrirRotaCliente(AppRouteNames.clientNovoPedidoPath);
            case 2:
              _abrirRotaCliente(AppRouteNames.clientPedidosPath);
            case 3:
              _abrirRotaCliente(AppRouteNames.clientNotificacoesPath);
            case 4:
              _abrirPerfil();
            default:
              setState(() => _currentIndex = index);
          }
        },
        type: BottomNavigationBarType.fixed,
        backgroundColor: AppColors.portalSurfaceDark,
        selectedItemColor: AppColors.portalGold,
        unselectedItemColor: AppColors.portalTextMuted,
        selectedFontSize: 11,
        unselectedFontSize: 11,
        items: [
          const BottomNavigationBarItem(
            icon: Icon(Icons.home_outlined),
            activeIcon: Icon(Icons.home),
            label: 'Início',
          ),
          BottomNavigationBarItem(
            icon: Container(
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: AppColors.portalGold,
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(
                Icons.add,
                color: AppColors.portalTextOnAccent,
                size: 20,
              ),
            ),
            label: 'Novo',
          ),
          const BottomNavigationBarItem(
            icon: Icon(Icons.receipt_long_outlined),
            label: 'Pedidos',
          ),
          const BottomNavigationBarItem(
            icon: Icon(Icons.notifications_none),
            label: 'Notificações',
          ),
          const BottomNavigationBarItem(
            icon: Icon(Icons.person_outline),
            label: 'Perfil',
          ),
        ],
      ),
    );
  }
}

class _IconActionButton extends StatelessWidget {
  final IconData icon;
  final bool showDot;
  final VoidCallback onTap;

  const _IconActionButton({
    required this.icon,
    this.showDot = false,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(10),
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          Container(
            width: 38,
            height: 38,
            decoration: BoxDecoration(
              color: AppColors.portalSurfaceDark,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: AppColors.portalBorderLight),
            ),
            child: Icon(icon, color: AppColors.portalTextSecondary, size: 20),
          ),
          if (showDot)
            Positioned(
              top: 6,
              right: 7,
              child: Container(
                width: 8,
                height: 8,
                decoration: const BoxDecoration(
                  color: AppColors.portalCyan,
                  shape: BoxShape.circle,
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _PedidoAtivoCard extends StatelessWidget {
  final String codigoTipo;
  final String paciente;
  final String trabalho;
  final String estado;
  final IconData icon;
  final VoidCallback? onTap;

  const _PedidoAtivoCard({
    required this.codigoTipo,
    required this.paciente,
    required this.trabalho,
    required this.estado,
    required this.icon,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppColors.portalSurfaceDark,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: AppColors.portalBorderLight),
        ),
        child: Row(
          children: [
            Container(
              width: 48,
              height: 48,
              decoration: BoxDecoration(
                color: AppColors.portalRoleBackground,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(icon, color: AppColors.portalCyan),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    codigoTipo,
                    style: const TextStyle(
                      color: AppColors.portalTextMuted,
                      fontSize: 11,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    paciente,
                    style: const TextStyle(
                      color: AppColors.portalTextPrimary,
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    trabalho,
                    style: const TextStyle(
                      color: AppColors.portalTextMuted,
                      fontSize: 13,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: AppColors.portalRoleBackground,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(
                  color: AppColors.portalCyan.withValues(alpha: 0.4),
                ),
              ),
              child: Text(
                estado,
                style: const TextStyle(
                  color: AppColors.portalCyan,
                  fontSize: 10,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            const SizedBox(width: 6),
            const Icon(Icons.chevron_right, color: AppColors.portalTextMuted),
          ],
        ),
      ),
    );
  }
}

class _ErroResumo extends StatelessWidget {
  const _ErroResumo({required this.mensagem, required this.onTentar});

  final String mensagem;
  final VoidCallback onTentar;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(
            mensagem,
            style: const TextStyle(color: Colors.redAccent, fontSize: 12),
          ),
        ),
        TextButton(onPressed: onTentar, child: const Text('Tentar')),
      ],
    );
  }
}

class _AtualizacaoItem extends StatelessWidget {
  final IconData icon;
  final String titulo;
  final String descricao;
  final String tempo;
  final bool naoLida;

  const _AtualizacaoItem({
    required this.icon,
    required this.titulo,
    required this.descricao,
    required this.tempo,
    this.naoLida = false,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            color: AppColors.portalUpdateBackground,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Icon(icon, color: AppColors.portalCyan, size: 22),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                titulo,
                style: const TextStyle(
                  color: AppColors.portalTextPrimary,
                  fontWeight: FontWeight.bold,
                  fontSize: 14,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                descricao,
                style: const TextStyle(
                  color: AppColors.portalDescriptionText,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                tempo,
                style: const TextStyle(
                  color: AppColors.portalTimestampText,
                  fontSize: 11,
                ),
              ),
            ],
          ),
        ),
        if (naoLida)
          Container(
            margin: const EdgeInsets.only(top: 4, left: 8),
            width: 8,
            height: 8,
            decoration: const BoxDecoration(
              color: AppColors.portalCyan,
              shape: BoxShape.circle,
            ),
          ),
      ],
    );
  }
}
