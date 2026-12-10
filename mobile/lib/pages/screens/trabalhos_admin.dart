import 'package:material_ui/material_ui.dart';

import '../route_names.dart';
import '../services/admin_api.dart';
import '../services/auth_api.dart';

class TrabalhosAdminPage extends StatefulWidget {
  const TrabalhosAdminPage({super.key});

  @override
  State<TrabalhosAdminPage> createState() => _TrabalhosAdminPageState();
}

class _TrabalhosAdminPageState extends State<TrabalhosAdminPage> {
  int _selectedIndex = 1; // "Trabalhos" está selecionado
  final AdminApi _api = AdminApi.instance;
  List<AdminTrabalho> _trabalhos = const [];
  bool _aCarregar = true;
  String? _erro;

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
      final trabalhos = await _api.listarTrabalhos();
      if (mounted) setState(() => _trabalhos = trabalhos);
    } on AuthApiException catch (error) {
      if (mounted) setState(() => _erro = error.message);
    } finally {
      if (mounted) setState(() => _aCarregar = false);
    }
  }

  static Color _corEstado(String estado) {
    final normalized = estado.toLowerCase();
    if (normalized.contains('conclu') || normalized.contains('avalia')) {
      return const Color(0xFF1EC8C8);
    }
    if (normalized.contains('espera') || normalized.contains('standby')) {
      return const Color(0xFFD9822B);
    }
    return const Color(0xFFE55353);
  }

  static String _formatarData(DateTime? data) {
    if (data == null) return 'Sem prazo definido';
    return '${data.day.toString().padLeft(2, '0')}/'
        '${data.month.toString().padLeft(2, '0')}/${data.year}';
  }

  // Paleta de cores do protótipo
  static const Color bgDark = Color(0xFF0D0D0D);
  static const Color cardDark = Color(0xFF161618);
  static const Color borderDark = Color(0xFF262629);
  static const Color goldPrimary = Color(0xFFD4AF37);
  static const Color goldLight = Color(0xFFF3D06B);
  static const Color textGrey = Color(0xFF8E8E93);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: bgDark,
      body: SafeArea(
        child: Column(
          children: [
            _buildTopHeader(),
            Expanded(
              child: Stack(
                children: [
                  SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(16, 20, 16, 90),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _buildPageHeader(),
                        const SizedBox(height: 20),
                        _buildCreateButton(context),
                        const SizedBox(height: 24),
                        _buildTrabalhosListSection(context),
                      ],
                    ),
                  ),
                  // Botão flutuante de tema (canto inferior esquerdo)
                  Positioned(
                    left: 16,
                    bottom: 16,
                    child: Container(
                      width: 44,
                      height: 44,
                      decoration: BoxDecoration(
                        color: cardDark,
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: goldPrimary.withValues(alpha: 0.4),
                        ),
                      ),
                      child: IconButton(
                        icon: const Icon(
                          Icons.wb_sunny_outlined,
                          color: goldPrimary,
                          size: 20,
                        ),
                        onPressed: () {
                          // TODO: Alternar tema claro/escuro
                        },
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: _buildBottomNavBar(),
    );
  }

  /// Cabeçalho superior fixo (Institucional + Logo + Perfil)
  Widget _buildTopHeader() {
    return Container(
      decoration: const BoxDecoration(
        color: bgDark,
        border: Border(bottom: BorderSide(color: borderDark, width: 1)),
      ),
      child: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(vertical: 6),
            color: const Color(0xFF121214),
            child: const Text(
              'ESTGV  •  TECNOLOGIAS E DESIGN DE MULTIMÉDIA — PI4',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: textGrey,
                fontSize: 9,
                letterSpacing: 1.2,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [goldLight, goldPrimary],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Center(
                    child: Text(
                      'D',
                      style: TextStyle(
                        color: Colors.black,
                        fontWeight: FontWeight.w900,
                        fontSize: 22,
                      ),
                    ),
                  ),
                ),
                const Spacer(),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: goldPrimary.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(
                      color: goldPrimary.withValues(alpha: 0.5),
                    ),
                  ),
                  child: const Text(
                    'ADMINISTRAD',
                    style: TextStyle(
                      color: goldPrimary,
                      fontSize: 10,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 0.8,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                _buildHeaderIconButton(
                  icon: Icons.notifications_none_rounded,
                  hasBadge: false,
                  onTap: () =>
                      Navigator.of(context)
                          .pushNamed(AppRouteNames.adminNotificacoesPath),
                ),
                const SizedBox(width: 8),
                _buildHeaderIconButton(
                  icon: Icons.logout_rounded,
                  hasBadge: false,
                  onTap: () {
                    AuthApi.currentSession = null;
                    Navigator.of(context).pushNamedAndRemoveUntil(
                      AppRouteNames.loginPath,
                      (route) => false,
                    );
                  },
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            child: Row(
              children: const [
                Icon(Icons.lock_outline, size: 13, color: textGrey),
                SizedBox(width: 6),
                Text(
                  'Sessão autorizada',
                  style: TextStyle(color: textGrey, fontSize: 11),
                ),
                Spacer(),
                Text(
                  'Catarina Domingos',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildHeaderIconButton({
    required IconData icon,
    required bool hasBadge,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(10),
      child: Container(
        width: 36,
        height: 36,
        decoration: BoxDecoration(
          color: cardDark,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: borderDark),
        ),
        child: Stack(
          alignment: Alignment.center,
          children: [
            Icon(icon, color: Colors.white70, size: 18),
            if (hasBadge)
              Positioned(
                top: 8,
                right: 9,
                child: Container(
                  width: 7,
                  height: 7,
                  decoration: const BoxDecoration(
                    color: Color(0xFFE53935),
                    shape: BoxShape.circle,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  /// Título da Página
  Widget _buildPageHeader() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: const [
        Text(
          'Gestão global de trabalhos',
          style: TextStyle(
            color: Colors.white,
            fontSize: 22,
            fontWeight: FontWeight.bold,
          ),
        ),
        SizedBox(height: 4),
        Text(
          'Filtros combináveis sobre a fonte de dados partilhada.',
          style: TextStyle(color: textGrey, fontSize: 12),
        ),
      ],
    );
  }

  /// Botão de Destaque Dourado para Criar Trabalho
  Widget _buildCreateButton(BuildContext context) {
    return Container(
      width: double.infinity,
      height: 48,
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [goldLight, goldPrimary],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(12),
      ),
      child: ElevatedButton.icon(
        onPressed: () async {
          final created = await Navigator.of(context)
              .pushNamed(AppRouteNames.adminCriarTrabalhoPath);
          if (created == true) _carregar();
        },
        style: ElevatedButton.styleFrom(
          backgroundColor: Colors.transparent,
          shadowColor: Colors.transparent,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
        icon: const Icon(Icons.add, color: Colors.black, size: 20),
        label: const Text(
          'Criar trabalho em nome de cliente',
          style: TextStyle(
            color: Colors.black,
            fontSize: 13,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
    );
  }

  /// Lista de Trabalhos do Laboratório
  Widget _buildTrabalhosListSection(BuildContext context) {
    final ordered = [..._trabalhos]
      ..sort((a, b) {
        if (a.dataLimite == null) return 1;
        if (b.dataLimite == null) return -1;
        return a.dataLimite!.compareTo(b.dataLimite!);
      });
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Trabalhos do laboratório',
          style: TextStyle(
            color: Colors.white,
            fontSize: 15,
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          _aCarregar
              ? 'A carregar trabalhos…'
              : '${_trabalhos.length} trabalhos',
          style: const TextStyle(color: textGrey, fontSize: 11),
        ),
        const SizedBox(height: 14),
        if (_erro != null)
          Row(
            children: [
              Expanded(
                child: Text(
                  _erro!,
                  style: const TextStyle(color: Colors.white70, fontSize: 12),
                ),
              ),
              IconButton(
                onPressed: _carregar,
                icon: const Icon(Icons.refresh, color: goldPrimary),
              ),
            ],
          )
        else if (_aCarregar)
          const Center(
            child: Padding(
              padding: EdgeInsets.all(20),
              child: CircularProgressIndicator(color: goldPrimary),
            ),
          )
        else if (ordered.isEmpty)
          const Text(
            'Não existem trabalhos registados.',
            style: TextStyle(color: textGrey, fontSize: 12),
          )
        else
          ...ordered.map(
            (trabalho) => Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: _buildTrabalhoCard(
                clientName: trabalho.paciente,
                code: '#${trabalho.id} · ${trabalho.natureza}',
                workType: '${trabalho.tipo} · ${trabalho.cliente}',
                doctor: 'Estado: ${trabalho.estado}',
                date: _formatarData(trabalho.dataLimite),
                daysLeft: trabalho.dataLimite == null
                    ? ''
                    : '${trabalho.dataLimite!.difference(DateTime.now()).inDays} dias',
                statusText: trabalho.estado.toUpperCase(),
                statusColor: _corEstado(trabalho.estado),
                onTap: () => Navigator.of(context).pushNamed(
                  AppRouteNames.adminTrabalhoDetalhePath,
                  arguments: trabalho,
                ),
              ),
            ),
          ),
      ],
    );
  }

  /// Cartão Individual de Trabalho (Clicável)[cite: 3]
  Widget _buildTrabalhoCard({
    required String clientName,
    required String code,
    required String workType,
    required String doctor,
    required String date,
    required String daysLeft,
    required String statusText,
    required Color statusColor,
    required VoidCallback onTap,
  }) {
    return Container(
      decoration: BoxDecoration(
        color: cardDark,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: borderDark),
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(14),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          clientName,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 15,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          code,
                          style: const TextStyle(color: textGrey, fontSize: 11),
                        ),
                      ],
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: statusColor.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(
                          color: statusColor.withValues(alpha: 0.4),
                        ),
                      ),
                      child: Text(
                        statusText,
                        style: TextStyle(
                          color: statusColor,
                          fontSize: 9,
                          fontWeight: FontWeight.bold,
                          letterSpacing: 0.5,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  workType,
                  style: const TextStyle(
                    color: Colors.white70,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  doctor,
                  style: const TextStyle(color: textGrey, fontSize: 12),
                ),
                const SizedBox(height: 14),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      date,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    Text(
                      daysLeft,
                      style: const TextStyle(color: textGrey, fontSize: 11),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  /// Barra de Navegação Inferior
  Widget _buildBottomNavBar() {
    return Container(
      height: 72,
      decoration: const BoxDecoration(
        color: Color(0xFF111113),
        border: Border(top: BorderSide(color: borderDark, width: 1)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceAround,
        children: [
          _buildNavItem(0, Icons.grid_view_rounded, 'Resumo', () {
            setState(() => _selectedIndex = 0);
            Navigator.of(context).pushReplacementNamed(AppRouteNames.adminPath);
          }),
          _buildNavItem(1, Icons.assignment_outlined, 'Trabalhos', () {
            setState(() => _selectedIndex = 1);
          }),
          _buildCreateNavItem(),
          _buildNavItem(3, Icons.person_outline_rounded, 'Perfil', () {
            setState(() => _selectedIndex = 3);
            Navigator.of(context).pushNamed(AppRouteNames.adminPerfilPath);
          }),
        ],
      ),
    );
  }

  Widget _buildNavItem(
    int index,
    IconData icon,
    String label,
    VoidCallback onTap,
  ) {
    final bool isSelected = _selectedIndex == index;
    return GestureDetector(
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, color: isSelected ? goldPrimary : textGrey, size: 22),
          const SizedBox(height: 4),
          Text(
            label,
            style: TextStyle(
              color: isSelected ? goldPrimary : textGrey,
              fontSize: 10,
              fontWeight: isSelected ? FontWeight.w600 : FontWeight.normal,
            ),
          ),
          const SizedBox(height: 3),
          Container(
            width: 14,
            height: 2,
            decoration: BoxDecoration(
              color: isSelected ? goldPrimary : Colors.transparent,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCreateNavItem() {
    return GestureDetector(
      onTap: () {
        Navigator.of(context).pushNamed(AppRouteNames.adminCriarTrabalhoPath);
      },
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Container(
            width: 40,
            height: 34,
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [goldLight, goldPrimary],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(10),
            ),
            child: const Icon(Icons.add, color: Colors.black, size: 22),
          ),
          const SizedBox(height: 4),
          const Text('Criar', style: TextStyle(color: textGrey, fontSize: 10)),
        ],
      ),
    );
  }
}
