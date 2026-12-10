# Backoffice do Laboratório

Projeto Django para o backoffice de um laboratório de próteses dentárias. A interface desktop usa templates Bootstrap e JavaScript `fetch` para consumir a API REST. A área de administração inclui autenticação, um painel e páginas de trabalhos, receção, histórico, clientes e colaboradores; em desenvolvimento, o projeto usa SQLite por omissão e pode ligar-se ao PostgreSQL do Neon através de `DATABASE_URL`.

## Requisitos

- Python 3.12
- Uma base de dados PostgreSQL no Neon (opcional para começar localmente)

## Preparar o ambiente

```bash
# Usa Python 3.12; se necessário, instala-o primeiro com uv.
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Se o comando `python3.12` não estiver no `PATH`, usa o caminho completo para o Python 3.12 instalado com uv: `$HOME/.local/bin/python3.12 -m venv .venv`.

Gera uma chave com `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"` e substitui `replace-with-a-random-secret` em `.env`. Para começar sem ligar ao Neon, deixa `DATABASE_URL` vazio: será usada uma base SQLite local.

## Executar

```bash
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Objetos SQL no PostgreSQL/Neon

As consultas ORM continuam a funcionar nos dois motores. No Neon, o Django
traduz as consultas ORM para SQL; para instalar também as vistas, triggers e
funções PostgreSQL do projeto, configura `DATABASE_URL` para o Neon e executa:

```bash
python manage.py install_postgresql_objects
```

O comando é idempotente e só funciona com PostgreSQL. Instala vistas de leitura
para utilizadores pendentes, trabalhos, receção e histórico de etapas; triggers
para atualizar `atualizado_em`; e funções para criar trabalhos, aprovar/rejeitar
utilizadores pendentes, gerir permissões, marcar notificações e criar notas
internas. Também garante as colunas de telemóvel e função/especialidade do
colaborador. As operações correspondentes da API usam essas funções no PostgreSQL;
com SQLite continuam a usar o ORM. Autenticação, validação, hashing de
palavras-passe e armazenamento de ficheiros permanecem na aplicação.

Para o Flutter Web local, permite a origem do servidor Flutter no `.env`:

```env
CORS_ALLOWED_ORIGINS=http://127.0.0.1:7357,http://localhost:7357
```

O Flutter usa `http://127.0.0.1:8000/api/v1/` por omissão. Se o servidor Flutter
usar outra origem, atualiza `CORS_ALLOWED_ORIGINS` com essa origem exata.

Na aplicação mobile, executa `flutter run` dentro de `mobile`. O emulador
Android liga ao servidor do computador através de `10.0.2.2`; num dispositivo
físico, define `API_BASE_URL` para o endereço LAN do computador, por exemplo:

```powershell
flutter run --dart-define=API_BASE_URL=http://192.168.1.20:8000/api/v1/
```

Nesse caso, inclui também o endereço do dispositivo/servidor em
`DJANGO_ALLOWED_HOSTS`. O manifesto Android de debug permite HTTP para
desenvolvimento local; utiliza HTTPS em builds de produção.

Mantém `DATABASE_URL` vazio nestes passos para preparar a base SQLite local. Depois, abre <http://127.0.0.1:8000/> para ver a página de boas-vindas e <http://127.0.0.1:8000/login/> para iniciar sessão. O painel está em <http://127.0.0.1:8000/dashboard/>, <http://127.0.0.1:8000/trabalhos/> permite consultar trabalhos, <http://127.0.0.1:8000/rececao-trabalhos/> a receção, <http://127.0.0.1:8000/historico/> o histórico, <http://127.0.0.1:8000/clientes/> os clientes, <http://127.0.0.1:8000/colaboradores/> a equipa, <http://127.0.0.1:8000/aceitar-utilizadores/> os pedidos de conta, <http://127.0.0.1:8000/notificacoes/> as notificações, <http://127.0.0.1:8000/permissoes/> os acessos delegados, <http://127.0.0.1:8000/configuracao-etapas/> a configuração das etapas e <http://127.0.0.1:8000/perfil/> o perfil do administrador. A administração Django está em <http://127.0.0.1:8000/admin/>.

## Ligar ao Neon

Coloca a connection string PostgreSQL fornecida pelo Neon em `DATABASE_URL` no `.env`. Mantém as credenciais privadas e não partilhes o `.env`; o ficheiro está excluído do Git. A ligação exige SSL.

Como a base de dados já existe, primeiro inspeciona o esquema antes de criar migrações ou executar `migrate`. Para gerar uma primeira referência dos modelos a partir das tabelas existentes:

```bash
python manage.py inspectdb
```

Os modelos das 22 tabelas existentes foram gerados em `core/models.py` e estão marcados como `managed = False`: o Django não tentará criar ou alterar essas tabelas através de migrações. `inspectdb` apenas lê o esquema; não consulta os registos. Revê os modelos antes de os usar e não executes `migrate` com `DATABASE_URL` apontado ao Neon sem decidir primeiro como gerir as tabelas próprias do Django. Não se executam migrações automaticamente ao iniciar o servidor.

## API

A API REST está versionada em `/api/v1/` e usa JWT com a tabela `utilizador` existente:

- `POST /api/v1/auth/token/` recebe `email` e `password` e devolve tokens `access` e `refresh`.
- `POST /api/v1/auth/token/refresh/` recebe um `refresh` e devolve um novo `access`.
- `GET /api/v1/auth/me/` devolve a conta autenticada e o perfil detetado.
- `GET` e `PATCH /api/v1/admin/perfil/` consultam ou atualizam o nome e o e-mail do administrador autenticado; `POST /api/v1/admin/perfil/alterar-palavra-passe/` altera a palavra-passe após validar a atual e confirmar a nova.
- `GET /api/v1/admin/administradores/` lista as contas administrativas registadas para administradores e colaboradores com a capacidade `gerir_administradores`.
- `GET` e `POST /api/v1/clientes/` listam ou criam clientes; `GET` e `PATCH /api/v1/clientes/{id}/` consultam ou atualizam um cliente. A gestão exige `gerir_clientes`; `criar_trabalhos` recebe apenas os nomes e identificadores de clientes para os selecionar num trabalho.
- `GET` e `POST /api/v1/colaboradores/` listam ou criam colaboradores; a criação exige `gerir_colaboradores` e devolve um convite de utilização única. `GET` e `PATCH /api/v1/colaboradores/{id}/` consultam ou atualizam dados, estado e permissões. A capacidade `gerir_administradores` permite consultar dados mínimos dos colaboradores e alterar apenas as suas permissões; `criar_trabalhos` recebe apenas os nomes e identificadores necessários para selecionar o médico responsável.
- As capacidades delegadas (`criar_trabalhos`, `gerir_trabalhos`, `historico_equipa`, `gerir_clientes`, `gerir_colaboradores`, `aceitar_utilizadores`, `gerir_notificacoes`, `gerir_administradores` e `configurar_etapas`) são guardadas na tabela `permissao_colaborador` e verificadas também pela API. `rececao_trabalhos` continua a controlar a fila de receção.
- `GET` e `POST /api/v1/convites/colaborador/` validam um convite e definem a palavra-passe da conta. O convite expira após sete dias e só pode ser utilizado uma vez. Sem serviço de e-mail configurado, o administrador deve copiar e enviar o link apresentado após a criação.
- `GET /api/v1/utilizadores/pendentes/` lista contas inativas com um perfil Cliente ou Colaborador também inativo; `POST /api/v1/utilizadores/{id}/aprovar/` ativa a conta e o respetivo perfil; `DELETE /api/v1/utilizadores/{id}/rejeitar/` elimina um pedido pendente.
- `GET /api/v1/notificacoes/` lista notificações da conta autenticada; `POST /api/v1/notificacoes/{id}/ler/` marca uma notificação própria como lida.
- `GET /api/v1/tipos-trabalho/` lista os tipos de trabalho; `GET` e `POST /api/v1/tipos-trabalho/{id}/etapas/` consultam ou acrescentam etapas ao modelo do tipo; `PATCH /api/v1/etapas-template/{id}/` altera o nome, a ordem ou o estado ativo de uma etapa. Estas operações só estão disponíveis para administradores.
- `GET /api/v1/trabalhos/` e `GET /api/v1/trabalhos/{id}/` expõem trabalhos em modo de leitura, com resultados limitados pelo perfil.
- `GET /api/v1/trabalhos/{id}/execucao/` consulta etapas, histórico, notas e ficheiros de um trabalho; `POST` no mesmo endereço guarda uma nota interna. Administradores e colaboradores podem aceder aos trabalhos operacionais que lhes estão disponíveis.
- `POST /api/v1/trabalhos/{id}/execucao/etapa/` permite atribuir ou assumir uma etapa, concluí-la, reabri-la, colocá-la em standby ou retomá-la. Cada transição é validada e registada na base de dados; as etapas não têm ordem obrigatória.
- `POST /api/v1/trabalhos/{id}/ficheiros/` guarda fotografias JPG, PNG, GIF ou WebP até 10 MB em `MEDIA_ROOT` e regista os metadados no Neon. `GET /api/v1/trabalhos/{id}/ficheiros/{file_id}/download/` permite à equipa transferir um ficheiro com autenticação.
- `GET /api/v1/encomendas/rececao/` lista pedidos em avaliação para administradores e colaboradores com a permissão de receção.
- `GET` e `POST /api/v1/permissoes/colaboradores/{id}/` consultam ou concedem permissões; `DELETE /api/v1/permissoes/colaboradores/{id}/{codigo}/` revoga uma permissão. Apenas administradores podem gerir delegações.

Envia o token de acesso no cabeçalho `Authorization: Bearer <access>`. O campo `password_hash` deve conter hashes compatíveis com os hashers do Django; nunca guardes palavras-passe em texto simples. Os restantes recursos da API devem ser acrescentados com permissões por perfil antes de expor operações de leitura ou escrita.

Para entrar na fila de aprovação, o registo deve criar a linha de `utilizador` inativa e a linha correspondente de `cliente` ou `colaborador`, também inativa. A aprovação ativa ambas. A rejeição remove o pedido e o perfil; se a conta já tiver dados operacionais associados, a eliminação é recusada para preservar o histórico.

Administradores veem todos os trabalhos; colaboradores veem trabalhos operacionais, excluindo os estados de conclusão e cancelamento; clientes veem apenas trabalhos associados ao seu próprio perfil, incluindo o histórico. Os templates de etapas ativos e inativos são copiados para os novos trabalhos do respetivo tipo.

As fotografias são armazenadas no sistema de ficheiros local, por omissão em `media/`. Configura `MEDIA_ROOT` para apontar para um volume persistente no ambiente onde o back office é executado; o diretório `media/` está excluído do Git.

A permissão atualmente disponível é `rececao_trabalhos`, gerida na página Permissões. O identificador `{id}` da rota de permissões é o `utilizador_id` do perfil de colaborador.

Na configuração de etapas, uma nova etapa também é inserida nos trabalhos em curso do tipo selecionado. Alterações de nome, ordem ou estado ativo são propagadas às etapas de trabalhos em curso; os trabalhos concluídos ou entregues e o respetivo histórico não são alterados. As etapas são desativadas em vez de eliminadas.
