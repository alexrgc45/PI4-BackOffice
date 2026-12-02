import 'package:file_saver/file_saver.dart';
import 'package:material_ui/material_ui.dart';

import '../services/auth_api.dart';
import '../services/cliente_api.dart';
import '../theme/app_colors.dart';
import 'cliente_widgets.dart';

/// Ecrã "Detalhe do pedido": mostra um trabalho do cliente.
///
/// Recebe apenas o [trabalhoId] e pede os dados atualizados à API
/// (GET trabalhos/{id}/), em vez de reaproveitar os da lista — assim
/// o detalhe está sempre atualizado, mesmo quando aberto a partir de
/// uma notificação.
///
/// A data_limite (interna do laboratório) nunca é mostrada.
class DetalhePedidoPage extends StatefulWidget {
  const DetalhePedidoPage({
    super.key,
    required this.trabalhoId,
    this.clienteApi,
  });

  final int trabalhoId;
  final ClienteApi? clienteApi;

  @override
  State<DetalhePedidoPage> createState() => _DetalhePedidoPageState();
}

class _DetalhePedidoPageState extends State<DetalhePedidoPage> {
  late final ClienteApi _api = widget.clienteApi ?? ClienteApi.instance;

  bool _aCarregar = true;
  bool _aCarregarPartilhado = true;
  String? _erro;
  String? _erroPartilhado;
  Trabalho? _trabalho;
  ConteudoPartilhado? _conteudoPartilhado;
  int? _ficheiroEmTransferencia;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  Future<void> _carregar() async {
    setState(() {
      _aCarregar = true;
      _aCarregarPartilhado = true;
      _erro = null;
      _erroPartilhado = null;
    });
    try {
      final trabalho = await _api.obterTrabalho(widget.trabalhoId);
      if (!mounted) return;
      setState(() => _trabalho = trabalho);
      try {
        final conteudo = await _api.obterConteudoPartilhado(widget.trabalhoId);
        if (!mounted) return;
        setState(() => _conteudoPartilhado = conteudo);
      } on AuthApiException catch (e) {
        if (!mounted) return;
        setState(() => _erroPartilhado = e.message);
      }
    } on AuthApiException catch (e) {
      if (!mounted) return;
      setState(() => _erro = e.message);
    } finally {
      if (mounted) {
        setState(() {
          _aCarregar = false;
          _aCarregarPartilhado = false;
        });
      }
    }
  }

  Future<void> _guardarFicheiro(FicheiroPartilhado ficheiro) async {
    setState(() => _ficheiroEmTransferencia = ficheiro.id);
    try {
      final bytes = await _api.transferirFicheiro(
        widget.trabalhoId,
        ficheiro.id,
      );
      final extensionIndex = ficheiro.nome.lastIndexOf('.');
      final extension = extensionIndex < 0
          ? ''
          : ficheiro.nome.substring(extensionIndex + 1);
      final name = extensionIndex < 0
          ? ficheiro.nome
          : ficheiro.nome.substring(0, extensionIndex);
      final savedPath = await FileSaver.instance.saveAs(
        name: name,
        bytes: bytes,
        fileExtension: extension,
        mimeType: MimeType.custom,
        customMimeType: ficheiro.tipoMime,
        dialogTitle: 'Guardar ficheiro partilhado',
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            savedPath == null
                ? 'A transferência foi cancelada.'
                : 'Ficheiro guardado com sucesso.',
          ),
        ),
      );
    } on AuthApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(e.message)));
    } on Exception catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Não foi possível guardar o ficheiro: $e')),
      );
    } finally {
      if (mounted) {
        setState(() => _ficheiroEmTransferencia = null);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.portalBgDark,
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ClienteCabecalho(
              secao: 'FICHA DO TRABALHO',
              titulo: 'Ficha do trabalho',
            ),
            Expanded(child: _buildConteudo()),
          ],
        ),
      ),
    );
  }

  Widget _buildConteudo() {
    final trabalho = _trabalho;

    if (_aCarregar && trabalho == null) {
      return const Center(
        child: CircularProgressIndicator(color: AppColors.portalGold),
      );
    }

    return RefreshIndicator(
      color: AppColors.portalGold,
      backgroundColor: AppColors.portalSurfaceDark,
      onRefresh: _carregar,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
        children: [
          if (_erro != null)
            ClienteErro(mensagem: _erro!, onTentarDeNovo: _carregar)
          else if (trabalho != null) ...[
            _buildCabecalhoTrabalho(trabalho),
            const SizedBox(height: 16),
            _buildEstadoProducao(trabalho),
            const SizedBox(height: 16),
            _buildResumo(trabalho),
            const SizedBox(height: 16),
            _buildConteudoPartilhado(),
          ],
        ],
      ),
    );
  }

  
  /// paciente e etiqueta de estado.
  Widget _buildCabecalhoTrabalho(Trabalho trabalho) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: AppColors.portalCardDark,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppColors.portalBorderSubtle),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '#${trabalho.id}',
            style: const TextStyle(
              color: AppColors.portalGold,
              fontSize: 11,
              fontWeight: FontWeight.w700,
              letterSpacing: 1.1,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            trabalho.tipoTrabalhoNome,
            style: const TextStyle(
              color: AppColors.portalTextPrimary,
              fontSize: 22,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            trabalho.pacienteNome,
            style: const TextStyle(
              color: AppColors.portalTextMuted,
              fontSize: 14,
            ),
          ),
          const SizedBox(height: 14),
          EtiquetaEstado(estado: trabalho.estado),
        ],
      ),
    );
  }

  /// "ESTADO DA PRODUÇÃO" — no Figma é isto que o cliente vê em vez da
  /// data limite (que é interna do laboratório).
  Widget _buildEstadoProducao(Trabalho trabalho) {
    final estado = EstadoInfo.de(trabalho.estado);
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.portalSurfaceDark,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.portalBorderLight),
      ),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: estado.cor.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Icon(Icons.inventory_2_outlined, color: estado.cor),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'ESTADO DA PRODUÇÃO',
                  style: TextStyle(
                    color: AppColors.portalTextMuted,
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 1.1,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  estado.texto,
                  style: const TextStyle(
                    color: AppColors.portalTextPrimary,
                    fontSize: 15,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  estado.terminado ? 'Produção terminada' : 'Produção em curso',
                  style: const TextStyle(
                    color: AppColors.portalTextMuted,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// "Resumo do trabalho" com os dados que a API devolve ao cliente.
  Widget _buildResumo(Trabalho trabalho) {
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 6),
      decoration: BoxDecoration(
        color: AppColors.portalSurfaceDark,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.portalBorderLight),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Resumo do trabalho',
            style: TextStyle(
              color: AppColors.portalTextPrimary,
              fontSize: 15,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 2),
          const Text(
            'Informação clínica disponibilizada ao cliente',
            style: TextStyle(color: AppColors.portalTextMuted, fontSize: 12),
          ),
          const SizedBox(height: 6),
          _InfoLinha(
            rotulo: 'PRÓXIMA CONSULTA',
            valor: formatarData(trabalho.dataProximaConsulta),
          ),
          const Divider(color: AppColors.portalBorderLight, height: 1),
          _InfoLinha(rotulo: 'PACIENTE', valor: trabalho.pacienteNome),
          const Divider(color: AppColors.portalBorderLight, height: 1),
          _InfoLinha(
            rotulo: 'NATUREZA DO TRABALHO',
            valor: trabalho.natureza ?? '—',
          ),
          const Divider(color: AppColors.portalBorderLight, height: 1),
          _InfoLinha(
            rotulo: 'TIPO DE TRABALHO',
            valor: trabalho.tipoTrabalhoNome,
          ),
          const Divider(color: AppColors.portalBorderLight, height: 1),
          _InfoLinha(rotulo: 'REFERÊNCIA', valor: '#${trabalho.id}'),
          const Divider(color: AppColors.portalBorderLight, height: 1),
          _InfoLinha(rotulo: 'ENCOMENDA', valor: trabalho.encomenda ?? '—'),
          if (trabalho.dataFinalizacao != null) ...[
            const Divider(color: AppColors.portalBorderLight, height: 1),
            _InfoLinha(
              rotulo: 'DATA DE FINALIZAÇÃO',
              valor: formatarData(trabalho.dataFinalizacao),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildConteudoPartilhado() {
    final conteudo = _conteudoPartilhado;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.portalSurfaceDark,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.portalBorderLight),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Notas e ficheiros partilhados',
            style: TextStyle(
              color: AppColors.portalTextPrimary,
              fontSize: 15,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 4),
          const Text(
            'Conteúdo disponibilizado pela clínica',
            style: TextStyle(color: AppColors.portalTextMuted, fontSize: 12),
          ),
          const SizedBox(height: 12),
          if (_aCarregarPartilhado)
            const Center(
              child: CircularProgressIndicator(color: AppColors.portalGold),
            )
          else if (_erroPartilhado != null)
            Text(
              _erroPartilhado!,
              style: const TextStyle(color: Colors.redAccent, fontSize: 12),
            )
          else if (conteudo == null ||
              (conteudo.notas.isEmpty && conteudo.ficheiros.isEmpty))
            const Text(
              'Ainda não foram partilhadas notas ou ficheiros.',
              style: TextStyle(color: AppColors.portalTextMuted, fontSize: 12),
            )
          else ...[
            for (final nota in conteudo.notas) ...[
              _buildNotaPartilhada(nota),
              const SizedBox(height: 8),
            ],
            for (final ficheiro in conteudo.ficheiros) ...[
              _buildFicheiroPartilhado(ficheiro),
              const SizedBox(height: 8),
            ],
          ],
        ],
      ),
    );
  }

  Widget _buildNotaPartilhada(NotaPartilhada nota) {
    return _cartaoConteudoPartilhado(
      icone: Icons.chat_bubble_outline,
      titulo: nota.conteudo,
      detalhe: [
        nota.autor,
        nota.criadaEm == null ? null : formatarData(nota.criadaEm),
      ].whereType<String>().join(' · '),
    );
  }

  Widget _buildFicheiroPartilhado(FicheiroPartilhado ficheiro) {
    final aTransferir = _ficheiroEmTransferencia == ficheiro.id;
    return _cartaoConteudoPartilhado(
      icone: Icons.description_outlined,
      titulo: ficheiro.nome,
      detalhe: [
        ficheiro.categoria,
        _formatarTamanho(ficheiro.tamanhoBytes),
        ficheiro.autor,
        ficheiro.enviadoEm == null
            ? null
            : formatarData(ficheiro.enviadoEm),
      ].whereType<String>().join(' · '),
      acao: OutlinedButton.icon(
        onPressed: _ficheiroEmTransferencia == null
            ? () => _guardarFicheiro(ficheiro)
            : null,
        icon: aTransferir
            ? const SizedBox(
                width: 14,
                height: 14,
                child: CircularProgressIndicator(
                  strokeWidth: 2,
                  color: AppColors.portalGold,
                ),
              )
            : const Icon(Icons.download_outlined, size: 16),
        label: Text(aTransferir ? 'A guardar' : 'Guardar'),
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.portalGold,
          side: const BorderSide(color: AppColors.portalBorderLight),
        ),
      ),
    );
  }

  Widget _cartaoConteudoPartilhado({
    required IconData icone,
    required String titulo,
    required String detalhe,
    Widget? acao,
  }) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.portalCardDark,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.portalBorderSubtle),
      ),
      child: Row(
        children: [
          Icon(icone, color: AppColors.portalGold, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  titulo,
                  style: const TextStyle(
                    color: AppColors.portalTextPrimary,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                if (detalhe.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    detalhe,
                    style: const TextStyle(
                      color: AppColors.portalTextMuted,
                      fontSize: 10,
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (acao != null) ...[
            const SizedBox(width: 8),
            acao,
          ],
        ],
      ),
    );
  }

  String _formatarTamanho(int? bytes) {
    if (bytes == null || bytes < 0) return 'Tamanho indisponível';
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }
}

class _InfoLinha extends StatelessWidget {
  const _InfoLinha({required this.rotulo, required this.valor});

  final String rotulo;
  final String valor;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        children: [
          Text(
            rotulo,
            style: const TextStyle(
              color: AppColors.portalTextMuted,
              fontSize: 10,
              fontWeight: FontWeight.w700,
              letterSpacing: 0.8,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              valor,
              textAlign: TextAlign.right,
              style: const TextStyle(
                color: AppColors.portalTextPrimary,
                fontSize: 13,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
