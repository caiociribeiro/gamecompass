# API do GameCompass

FastAPI em Python 3.12. Cuida de contas e sessões, das reações aos jogos, da leitura do catálogo no Neo4j e do cálculo das recomendações com o motor `rules_v1`, que está congelado. Sobe pelo `docker compose` da raiz (veja o [README principal](../README.md)).

- Swagger: http://localhost:8000/docs
- Saúde: http://localhost:8000/health e http://localhost:8000/health/neo4j

## Estrutura

| Caminho | O que faz |
|---|---|
| `app/main.py` | Cria a aplicação, o driver do Neo4j e o cliente da Steam |
| `app/auth_routes.py` | Cadastro, login, sessão, troca de senha, perfil e e-mail sob demanda |
| `app/interaction_routes.py` | Visualizações, curtidas e histórico |
| `app/catalog_routes.py` | Hardware, jogos, busca por nome, sugestões de âncora e candidatos |
| `app/recommendation_routes.py` | `POST /api/recommendations` e comparação de um jogo |
| `app/services/recommendation_engine.py`, `affinity.py` | Motor `rules_v1`: afinidade e comparação de requisitos |
| `app/services/hardware.py`, `game_graph.py` | Leitura do índice de hardware e dos jogos no grafo |
| `app/services/users.py`, `auth.py` | Contas, sessões e interações no Neo4j; senhas e limitador de login |
| `app/services/steam.py` | Consulta pública à Steam com cache |
| `app/evaluate_rules.py`, `app/evaluate_gold.py` | Avaliação offline do motor |
| `perf/` | Medição de tempo de resposta e carga |

`app/services/hardware.py` reaproveita os módulos de interpretação e matching de `scripts/` (montados como volume de leitura em `/workspace/scripts`). Assim, a API refaz o matching dos requisitos com as notas atuais do hardware.

## Cálculo das recomendações

`POST /api/recommendations` recebe três `anchorIds` distintos, `genres`, `themes` e `hardware` (`cpuId`, `gpuId`, `ramGb`, `os` e, no Windows, `windowsVersion`). Pontuações, requisitos e dados de conta nunca vêm no corpo: a API lê tudo do Neo4j.

A resposta traz `items` (requisitos atendidos), `pending` (com afinidade, aguardando validação), `excluded` (com restrição), `anchors`, `issues`, `source`, `calculation` e `interactions`. `calculation` informa `engine_version: rules_v1`, a versão do índice, o limiar e os hashes de hardware e curadoria.

Dois campos são calculados fora do `rules_v1`, em módulos próprios, e não mudam os grupos acima:
- **`upgrades`** (`services/upgrade_advisor.py`): para os jogos de `excluded`, qual troca de uma peça só (CPU, GPU ou RAM) faz cada um passar a rodar, repetindo a validação do motor com a peça trocada. Cada opção tem degraus com o nível exigido, os modelos de menor desempenho que bastam (um por fabricante) e os jogos liberados. Não considera preço nem compatibilidade física.
- **`below`** (`services/below_cut.py`): os candidatos abaixo do corte de afinidade, do mais próximo ao mais distante (até 12, com o total), e quanto cada dimensão somou (`breakdown`). A nota exibida é sempre a do motor.

**Afinidade (0 a 100, limiar 28):** gêneros escolhidos 40%, gêneros das âncoras 25%, temáticas escolhidas 15%, temáticas das âncoras 15% e estúdio em comum 5%.
- **Preferências:** medem a fração atendida.
- **Âncoras:** usam interseção/união (Jaccard), com as três semelhanças agregadas em 60/25/15%.
- **Dados ausentes:** dimensões sem dados saem da conta, e os pesos restantes são normalizados.
- **Desempate:** título e AppID.

São pesos heurísticos do protótipo, não probabilidades.

**Requisitos:** CPU, GPU, RAM e sistema são comparados com os mínimos e os recomendados.
- **Alternativas:** numa lista de opções, uma opção publicada e identificada basta para comprovar o atendimento.
- **Falha:** uma falha conhecida nos mínimos impede a aprovação.
- **Pendências:** campos ausentes ou não identificados ficam pendentes, sem aprovação automática.
- **Troca de peça:** para uma peça abaixo do requisito, a API sugere o modelo do catálogo de menor faixa que atende. Não considera preço nem compatibilidade física.

`POST /api/games/{appid}/comparison` faz o mesmo cálculo para um jogo só e aceita `hardware: null`.

**Erros:**
- **422:** um componente removido do catálogo.
- **503:** o banco está fora do ar. Não há cálculo alternativo.

A paridade com a implementação de referência do TCC1 está em `tests/fixtures/engine_parity.json`. Para regerar: `node tests/generate_engine_parity.mjs`.

## Contas e perfil

As contas ficam no Neo4j como `(:User)-[:HAS_SESSION]->(:Session)`. O perfil fica em propriedades do `User`: `genres`, `themes`, `anchor_ids` e `hw_*`. Ele não tem ligação com `:Game`, para que recarregar o catálogo nunca afete as contas.

| Rota | Função |
|---|---|
| `POST /api/auth/register` | Cria a conta e abre a sessão; exige `adult: true` (declaração de 18 anos) |
| `POST /api/auth/login` | Abre a sessão; a mesma mensagem para e-mail ou senha inválidos |
| `POST /api/auth/logout` | Revoga a sessão no servidor |
| `GET /api/auth/me` | Nome, ID e perfil da sessão atual (401 sem sessão) |
| `GET /api/me/account` | E-mail da conta, pedido só pela tela de Conta |
| `POST /api/me/email` | Troca o e-mail, com a senha atual; 409 se já for de outra conta |
| `GET /api/me/export` | Cópia em JSON de tudo o que o banco guarda sobre a conta, sem o hash da senha nem o das sessões |
| `POST /api/auth/password` | Troca a senha e encerra as demais sessões |
| `PATCH /api/me/profile` | Atualização parcial do perfil; `hardware: null` limpa o computador |

**Segurança:**
- **Senhas:** Argon2id, com no mínimo 8 caracteres.
- **Sessão:** cookie `gc_session` (`HttpOnly`, `SameSite=Lax`, 7 dias). O banco guarda só o SHA-256 do token. Use `SESSION_COOKIE_SECURE=true` atrás de HTTPS.
- **E-mail:** as respostas de conta não trazem o e-mail.
- **Usuário:** vem sempre da sessão. Campos extras são rejeitados.
- **Origem:** rotas que alteram dados recusam `Origin` fora de `ALLOWED_ORIGINS`.
- **Limitador de login:** cinco erros em cinco minutos bloqueiam aquele IP e e-mail (e a troca de senha e a exclusão, por conta). A tentativa é contada antes de conferir a senha, numa operação só, para que pedidos simultâneos não passem juntos. Cinquenta erros em dez minutos, em quaisquer e-mails, bloqueiam o login daquele endereço; quem acerta não gasta essa cota. As tentativas ficam no Neo4j, em nós `:LoginAttempt`, com a chave em SHA-256 e sem e-mail nem IP em texto. Todos os processos da API usam a mesma contagem.
- **Senhas óbvias:** `app/services/password_rules.py` recusa, no cadastro e na troca, palavras comuns (mesmo com números em volta), só números, repetições e o próprio e-mail. Contas antigas continuam entrando.
- **Limite de cadastros:** 30 tentativas por hora e por endereço, com a mesma contagem no Neo4j. É folgado porque uma turma inteira costuma ter um endereço só.
- **Limite de sugestões:** fica no servidor do site (`frontend/nginx.conf.template`): 5 pedidos por segundo por endereço, com folga de 30. Busca, ficha e comparação (`/api/games`) têm 10 por segundo, com folga de 120.
- **Endereço de quem pede:** o site informa em `X-Forwarded-For`, e a API só aceita a informação vinda da rede do Docker (`FORWARDED_ALLOW_IPS`). Com outro servidor na frente do site (hospedagem, CDN), o nginx precisa saber em quem confiar (`set_real_ip_from`); sem isso, todas as pessoas contariam como um endereço só.
- **Cabeçalhos (`app/http_headers.py`):** as respostas saem com `Cache-Control: no-store`, menos as listas públicas (`/api/hardware`, `/api/prices` e `/api/games/anchors`), que ficam 5 minutos no navegador e depois são conferidas por `ETag`.
- **Contêiner:** a API roda sem administrador, e a imagem não leva os testes.
- **Conta de demonstração (opcional):** defina `DEMO_EMAIL` e `DEMO_PASSWORD` no `.env` e rode `docker compose run --rm --no-deps api python -m app.seed_demo`.
- **Exclusão:** deixa só `(:DeletedAccount {id, deleted_at})`, para que um backup antigo não traga a conta de volta. A marca vence em 24 meses. **Ao guardar um dado novo sobre a conta, inclua-o em `/api/me/export`, na exclusão e na política.**
- **Limitação:** não há recuperação de senha por e-mail nem verificação de e-mail.

## Interações com jogos

Cada par conta-jogo tem uma relação `(:User)-[:INTERACTED {reaction, views, reacted_at, first_viewed_at, last_viewed_at, wishlisted_at}]->(:Game)`. Só jogos do catálogo aceitam interação. A recarga do catálogo troca só `HAS_GENRE`, `HAS_TAG`, `MADE_BY` e `REQUIRES`, então as interações sobrevivem.

| Rota | Função |
|---|---|
| `POST /api/me/games/{appid}/view` | Soma uma visualização |
| `PUT /api/me/games/{appid}/reaction` | `liked`, `disliked` ou `null` (remove a reação) |
| `PUT /api/me/games/{appid}/wishlist` | `{"saved": true/false}`: marca ou desmarca na lista quero jogar (não entra no cálculo) |
| `GET /api/me/interactions` | Histórico, do mais recente ao mais antigo |
| `DELETE /api/me/interactions` | Apaga visualizações e reações e diz quantos registros removeu; a lista quero jogar fica |

Efeito nas recomendações:
- **Não curtidos:** saem de todas as listas.
- **Curtidos:** até 10 viram âncoras extras de afinidade, sem substituir as 3 do perfil.
- **Aprendizado (`rules_v2`, `app/services/reaction_learning.py`):** com 3 reações ou mais, as 30 mais recentes dão a cada gênero e temática uma nota de -1 a +1: curtidas menos não curtidas com a faceta, descontado o que se esperaria por acaso pela frequência dela no catálogo, divididas pelo total de reações + 2. Sem o desconto, as facetas mais comuns (Ação está em dois terços dos jogos) subiam quase o catálogo inteiro. A afinidade de um jogo muda pela soma das notas das facetas dele vezes 15, com teto de ±15 pontos, antes do corte de 28%. Jogos já avaliados não são ajustados. O ajuste aparece em `learning` (base, deslocamento e facetas) e como motivo ("Subiu 9 pontos porque você curtiu jogos com Terror."); `calculation.engine_version` diz `rules_v2` quando ele foi aplicado.
- **Sem reações (ou menos de 3):** o resultado é idêntico ao `rules_v1` puro.
- **Casos de ouro da afinidade:** `data/evaluation/affinity_cases.json`, escritos antes do aprendizado; teste em `tests/test_affinity_cases.py`.

## Histórico de sugestões

Cada `POST /api/recommendations` feito com sessão guarda um retrato em `(:User)-[:SUGGESTED]->(:SuggestionRun)`: o perfil usado (gêneros, temáticas, âncoras e computador) e os jogos sugeridos com a afinidade (até 30 por grupo). Um resultado igual ao último só atualiza `last_seen_at`, porque a página de sugestões busca sozinha a cada visita. Ficam os 20 retratos mais recentes; excluir a conta apaga todos. O histórico fica fora do `rules_v1` e uma falha ao gravá-lo não derruba as sugestões (vira um aviso em `issues`). O backup das contas (`scripts/backup_accounts.py`) leva o histórico junto.

| Rota | Função |
|---|---|
| `GET /api/me/suggestions` | Retratos, do mais recente ao mais antigo, com os nomes dos jogos que ainda estão no catálogo |
| `DELETE /api/me/suggestions` | Apaga o histórico de sugestões e diz quantos retratos removeu |

## Preços em várias lojas

`scripts/update_prices.py` grava `(:Game)-[:SOLD_AT {price, regular, cut, url, expires_at, checked_at}]->(:Store)` com dados do IsThereAnyDeal. O jogo é achado pelo código da Steam, nunca pelo nome. Oferta vencida ou consultada há mais de 3 dias não é devolvida. O preço é só informação: não entra na afinidade nem no corte.

`age_rating` é a classificação indicativa brasileira que a Steam informa (`ratings.dejus`): `L`, `6`, `10`, `12`, `14`, `16`, `18` ou `null`. Aparece como selo e também não entra no cálculo.

| Rota | Função |
|---|---|
| `GET /api/prices` | Menor preço atual de cada jogo, para os cards e os filtros |
| `GET /api/games/{appid}/prices` | Todas as lojas de um jogo, da mais barata à mais cara, com o menor preço já visto |

## Leitura do catálogo

| Rota | Resposta |
|---|---|
| `GET /api/hardware` | CPUs e GPUs `manual_v1` carregadas |
| `GET /api/games?appids=123,456` | Até 30 jogos, do grafo ou, se faltarem, da Steam |
| `GET /api/games/{appid}` | Detalhes de um jogo |
| `GET /api/games/{appid}/similar` | Até 6 jogos do catálogo com gêneros, temáticas e estúdio em comum (sem os não curtidos da sessão) |
| `GET /api/games/search?q=nome` | Busca por nome: primeiro nos títulos do catálogo, depois a Steam completa a lista (até 20, sem repetir). Com `&source=catalog`, responde na hora só com o catálogo; a tela faz as duas consultas juntas |
| `GET /api/games/anchors` | Sugestões editoriais de âncora (`data/catalog/anchor_suggestions.json`), lidas do catálogo; a Steam só é consultada para alguma que falte |
| `GET /api/games/discover` | Candidatos ligados às âncoras por gênero e temática |

A busca por nome ignora maiúsculas, acentos e pontuação; todas as palavras precisam aparecer, e títulos que começam com a busca vêm primeiro. Se a Steam falhar, a busca devolve o que o catálogo achou, com um aviso em `issues`; só responde 502/503 quando o catálogo não achou nada e a Steam falhou.

O cache da Steam guarda até 128 consultas por seis horas, com no máximo três chamadas simultâneas por processo. Falhas ficam visíveis e não viram dados fictícios.

## Testes

```bash
docker compose run --rm --no-deps -v "$PWD/backend:/app" api python -m unittest discover -s tests -v
```

Os testes HTTP usam fixtures e um repositório de contas em memória; não dependem de Neo4j nem da Steam. A persistência real tem um teste próprio, que precisa do banco no ar:

```bash
docker compose run --rm -v "$PWD/backend:/app" -e GAMECOMPASS_TEST_NEO4J=1 api python -m unittest discover -s tests -p "test_users_neo4j.py" -v
```

O teste de ponta a ponta pela API fica em [`../tests/e2e/test_api_flow.py`](../tests/e2e/test_api_flow.py). Ele só usa a biblioteca padrão e roda contra a pilha no ar, a partir da raiz do repositório:

```bash
GAMECOMPASS_E2E=1 python3 tests/e2e/test_api_flow.py
```

## Avaliação do motor

- **Casos de ouro:** 22 casos com o veredito esperado escrito à mão. Estão em [`data/evaluation`](../data/evaluation/README.md) e rodam no CI pelo `tests/test_gold_cases.py`. O resultado atual é 19 corretos, 3 divergências conhecidas e nenhum falso positivo. Relatório: `python -m app.evaluate_gold`, na pasta `backend`.
- **Avaliação offline:** roda o motor sobre o catálogo carregado com perfis simulados, ou com os seus em `--scenarios arquivo.json`:

  ```bash
  docker compose run --rm --no-deps api python -m app.evaluate_rules --auto 30 --top 5
  ```

## Desempenho

Tempo de resposta por rota e comportamento sob carga, com método e como repetir: [`perf/README.md`](perf/README.md). A API sobe com 4 processos (`API_WORKERS`, padrão 4). Com 20 pedidos de sugestões simultâneos, cada um espera ~1,7 s; com 1 processo, eram ~7 s.
