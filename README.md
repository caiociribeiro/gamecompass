# GameCompass

Recomenda jogos da Steam que combinam com o gosto da pessoa e que rodam no computador dela. A pessoa escolhe gêneros e temáticas, três jogos que já aprovou (as âncoras) e informa o computador. A API calcula a afinidade com o motor `rules_v1` e compara o computador com os requisitos mínimos e recomendados de cada jogo.

Protótipo do TCC. O catálogo tem 250 jogos reais e um índice manual de 412 CPUs e GPUs.

## Como funciona

```text
Navegador (React, :5173) ──/api──▶ API FastAPI (:8000) ──▶ Neo4j (jogos, peças, contas)
                                        │
                                        └──▶ Steam (complemento: busca além do catálogo e jogos fora dele, com cache)

Pipeline Python (scripts/) ──▶ coleta na Steam, interpreta requisitos, cruza com o índice de hardware ──▶ Neo4j
```

| Parte | Onde | Documentação |
|---|---|---|
| Interface | `frontend/` | [frontend/README.md](frontend/README.md) |
| API e motor de recomendação | `backend/` | [backend/README.md](backend/README.md) |
| Pipeline do catálogo | `scripts/` | [data/catalog/GAMES.md](data/catalog/GAMES.md) (jogos) e [data/catalog/README.md](data/catalog/README.md) (hardware) |
| Dados versionados | `data/catalog/`, `data/evaluation/` | [data/README.md](data/README.md) |

## Começar

Precisa de Git e Docker com Compose v2. No Windows, use o Docker Desktop com contêineres Linux.

```bash
git clone https://github.com/caiociribeiro/gamecompass.git && cd gamecompass
```

```bash
test -f .env || cp .env.example .env
```

No PowerShell: `if (-not (Test-Path .env)) { Copy-Item .env.example .env }`.

```bash
docker compose up --build -d
```

Isso sobe o Neo4j, carrega o catálogo, sobe a API e o site, nessa ordem. O site só inicia quando a API passa no healthcheck.

| Serviço | Endereço |
|---|---|
| Site | http://localhost:5173 |
| API (Swagger) | http://localhost:8000/docs |
| Saúde da API e do banco | http://localhost:8000/health e http://localhost:8000/health/neo4j |
| Neo4j Browser | http://localhost:7474 |

As portas ficam presas ao `127.0.0.1` e podem ser trocadas no `.env`. Ao publicar o site em outra porta, inclua a nova origem em `ALLOWED_ORIGINS`, ou a API recusa cadastro e perfil. `API_WORKERS` define quantos processos a API usa (padrão 4).

O `.env` define a senha local do Neo4j (`compass_secret`) e é ignorado pelo Git. `NEO4J_AUTH` só vale na criação do volume: mudar a senha depois não altera um banco que já existe. O Neo4j está fixo na 5.26.35. Um banco criado pela 5.23.0 é atualizado sozinho no primeiro `up`, mas não volta para a versão antiga: faça antes o [backup das contas](#backup-das-contas).

O catálogo já vem pronto. A cada `up`, o serviço `catalog` confere o Neo4j e, se o banco estiver vazio ou desatualizado, carrega as 412 peças e os 250 jogos versionados em `data/catalog/`. Num banco novo isso leva menos de um minuto, e nos `up` seguintes só confere. A API só sobe depois disso. Não é preciso coletar nada da Steam nem rodar scripts.

Para **atualizar** o catálogo (trocar jogos, revisar requisitos ou peças), quem mantém o projeto roda o `scripts/update_catalog.py` e versiona o `data/catalog/games_manual_v1.json` que ele gera. No próximo `up`, todas as máquinas recebem a versão nova, e os jogos que saíram da seleção são removidos (exceto os que têm reação de alguma conta). O passo a passo está em [data/catalog/GAMES.md](data/catalog/GAMES.md#atualizar-o-catálogo).

## Testes

| O quê | Comando | No CI |
|---|---|---|
| API | `docker compose run --rm --no-deps -v "$PWD/backend:/app" api python -m unittest discover -s tests -v` | Sim |
| Scripts de dados | `python -m unittest discover -s scripts -p "test_*.py" -v` | Sim |
| Frontend (lint, unidade, interface e build) | `cd frontend && npm run lint && npm test && npm run build` | Sim |
| Alertas de segurança nas dependências | `cd frontend && npm audit` | Em `dependencias.yml`: quando elas mudam e toda segunda |
| API e carregadores com Neo4j real | `GAMECOMPASS_TEST_NEO4J=1` em `test_users_neo4j.py`; `scripts/test_*_loader.py --integration` | Sim (job `neo4j`) |
| Ponta a ponta pela API | `GAMECOMPASS_E2E=1 python3 tests/e2e/test_api_flow.py` | Sim (job `neo4j`) |
| Ponta a ponta no navegador | `cd frontend && npm run e2e` | Sim (job `browser`, que sobe o projeto inteiro do zero) |
| Servidor do site | `GAMECOMPASS_SITE=http://127.0.0.1:5173 python3 tests/e2e/test_site_server.py` | Sim (job `docker`) |

Para rodar os testes da API e dos scripts fora do Docker, crie um ambiente virtual na raiz (Python 3.12, a mesma versão do CI):

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt -r scripts/requirements.txt
cd backend && ../.venv/bin/python -m unittest discover -s tests -v
```

No Windows, troque `.venv/bin/` por `.venv\Scripts\`. Os testes funcionam no Windows sem configuração extra: toda leitura e escrita de arquivo de texto passa `encoding="utf-8"`, porque o padrão do Windows não é UTF-8 e quebraria os acentos. Mantenha isso ao escrever código novo.

O CI (`.github/workflows/ci.yml`) roda em todo pull request e em todo push para o `master`, sem Steam nem segredos. O job `neo4j` sobe um Neo4j 5.26 vazio e descartável, carrega o catálogo versionado, confere que uma segunda carga não muda nada e roda os testes com banco real e o ponta a ponta pela API. Os testes de ponta a ponta criam uma conta descartável e a apagam no fim (no CI, ela some com o banco do job).

## Pastas

| Pasta | Conteúdo |
|---|---|
| `frontend/` | Site React, testes, roteiro Playwright e medições das telas |
| `backend/` | API, motor `rules_v1`, testes e medições de carga |
| `scripts/` | Coleta, processamento e carga do catálogo, com os testes de cada etapa |
| `data/catalog/` | Seleção de jogos, jogos processados (`games_manual_v1.json`), índice de hardware, aliases, curadoria e revisões |
| `data/evaluation/` | Casos de ouro do motor e o relatório |
| `tests/e2e/` | Teste de ponta a ponta pela API |
| `data/raw/`, `data/processed/` | Coletas da Steam e arquivos intermediários; locais, fora do Git |

## Dia a dia

```bash
docker compose logs --tail=100 api neo4j
```

```bash
docker compose up -d --build frontend
```

```bash
docker compose down
```

O `down` encerra os serviços e preserva os volumes. **Não use `docker compose down -v`**: o `-v` apaga o volume do Neo4j, com contas, catálogo e interações.

### Preços de várias lojas

O serviço `prices` consulta Steam, Epic Games, GOG, Nuuvem e Battle.net a cada 12 horas, pela API do [IsThereAnyDeal](https://isthereanydeal.com/). É opcional: crie uma chave em https://isthereanydeal.com/apps/my/, coloque em `ITAD_API_KEY` no `.env` e rode `docker compose up -d`. Sem a chave, o site mostra só o preço da Steam que veio no catálogo. Para atualizar na hora:

```bash
docker compose run --rm data python scripts/update_prices.py --force
```

### Backup das contas

O catálogo volta sozinho a partir dos arquivos versionados; as contas não. Para guardar contas, perfis, reações e a lista quero jogar:

```bash
docker compose run --rm data python scripts/backup_accounts.py export
```

O serviço `backup` faz uma cópia por dia e apaga as que têm mais de 30 dias. Ele só apaga arquivos com o nome `contas-<data>-<hora>.json`, e nunca quando o banco está sem contas. Os registros dele aparecem em `docker compose logs backup`. **As cópias ficam no mesmo computador do banco:** guarde uma em outro lugar seguro de vez em quando, porque um disco quebrado leva as duas.

O comando acima faz uma cópia na hora, por exemplo antes de uma atualização. O arquivo vai para `data/backups/contas-<data>.json`, fora do Git e legível só pelo seu usuário, porque tem e-mails e hashes de senha. Para restaurar (num banco novo, depois de o catálogo carregar):

```bash
docker compose run --rm data python scripts/backup_accounts.py restore --input data/backups/contas-<data>.json
```

O histórico de sugestões também volta. Restaurar de novo não duplica nada. Sessões não entram no backup: cada pessoa só precisa entrar de novo. Reações a jogos que saíram do catálogo são contadas como puladas. Contas excluídas não voltam: a restauração confere as exclusões anotadas no banco e em todos os backups `contas-*.json` da mesma pasta. Por isso, num banco novo, deixe ali também o backup mais recente. Uma exclusão feita depois do último backup se perde junto com o banco.

### Idade, privacidade e prazos

O GameCompass é só para maiores de 18 anos: o cadastro e o modo visitante pedem uma declaração. A política fica em `/privacidade`. **Antes de publicar, preencha o responsável e o e-mail em `frontend/src/data/contact.ts`.**

O serviço `cleanup` roda uma vez por dia e apaga contas sem login há 24 meses e sessões vencidas. Para só contar o que sairia:

```bash
docker compose run --rm data python scripts/purge_old_data.py --dry-run
```

## Limites do protótipo

- **Afinidade:** os pesos são heurísticos e não representam probabilidade. A avaliação com usuários ainda é necessária.
- **Requisitos:** a comparação usa um índice manual aproximado de CPUs e GPUs. Não garante FPS e não confere VRAM, DirectX, instruções ou espaço em disco. O que não dá para comprovar fica pendente.
- **Catálogo:** são 250 jogos escolhidos. O grafo não cobre toda a loja da Steam.
- **Contas:** não há recuperação de senha por e-mail.
