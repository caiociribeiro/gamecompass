# Dados do GameCompass

Esta pasta guarda o catálogo que a aplicação usa: os jogos e as peças de hardware. O Neo4j é o banco da aplicação; os arquivos daqui permitem reconstruí-lo em qualquer computador.

## O que está versionado

| Arquivo | Conteúdo |
| --- | --- |
| `catalog/games.json` | Seleção dos 120 AppIDs, vocabulário de temáticas, justificativa editorial e gêneros editoriais |
| `catalog/games_manual_v1.json` | Catálogo processado: é o que o serviço `catalog` carrega no Neo4j a cada `docker compose up` |
| `catalog/hardware_manual_v1.csv` | Índice manual de CPUs e GPUs (`performance_score`, fonte, data e notas) |
| `catalog/hardware_aliases.json` | Nomes alternativos das peças |
| `catalog/requirements_curation.json` | Referências manuais para requisitos genéricos ("estimativas") |
| `catalog/anchor_suggestions.json` | As 8 sugestões editoriais de âncora |
| `catalog/games_queries.cypher` | Consultas de exemplo no grafo |
| `evaluation/` | Casos de ouro do motor e o relatório da avaliação |

`raw/` (coletas brutas da Steam) e `processed/` (saídas intermediárias) ficam fora do Git.

O `.gitattributes` mantém `data/catalog/**` e `data/evaluation/**` sem conversão de fim de linha. Não mude isso: os hashes gravados no catálogo processado dependem dos bytes exatos dos arquivos.

## Como o catálogo chega ao Neo4j

1. `scripts/update_catalog.py` lê a seleção, as coletas da Steam, o índice de hardware, os aliases e a curadoria, e grava `catalog/games_manual_v1.json`.
2. A cada `docker compose up`, o serviço `catalog` roda `scripts/seed_catalog.py`, que deixa o Neo4j igual ao arquivo versionado. Jogos que saíram da seleção são removidos, exceto os que têm interação de alguma conta.
3. A API lê jogos, gêneros, temáticas e peças do grafo. A Steam só complementa (busca de jogos fora do catálogo e capas).

O passo a passo para atualizar o catálogo está em [catalog/GAMES.md](catalog/GAMES.md#atualizar-o-catálogo). A coleta nova (`--fetch`) precisa de uma rede que alcance a Steam.

## Mais detalhes

- [catalog/README.md](catalog/README.md): base de hardware, armazenamento e lotes de peças.
- [catalog/SCORING.md](catalog/SCORING.md): como as peças recebem `performance_score`.
- [catalog/GAMES.md](catalog/GAMES.md): seleção dos jogos e atualização do catálogo.
- [evaluation/README.md](evaluation/README.md): casos de ouro.

## Formato antigo (PassMark)

O protótipo inicial usava pontuações PassMark (`passmark_score`). O índice atual é o manual (`manual_v1`, campo `performance_score`). Os scripts `hardware_catalog.py` e `load_hardware.py` ainda aceitam `--format passmark` por compatibilidade, mas esse formato não é usado pela aplicação. Os dados do PassMark têm restrições de uso e republicação e não fazem parte do repositório.
