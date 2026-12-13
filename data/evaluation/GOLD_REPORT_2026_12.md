# Relatório dos casos de ouro, 13/12/2026

Motor `rules_v1`, índice `manual_v1`, catálogo de hardware com 327 peças e 196 regras de curadoria. Os 22 casos são os mesmos do [relatório de 10/11/2026](GOLD_REPORT_2026_11.md), que registrou 19 acertos e 3 divergências conhecidas; esta rodada corrige as três. Reproduzir: `docker compose run --rm -v "$PWD:/workspace" -e GAMECOMPASS_ROOT=/workspace -w /workspace/backend api python -m app.evaluate_gold`. Os casos e os motivos estão em `gold_cases.json`; o teste automático é `backend/tests/test_gold_cases.py`.

## Como ler

- **Falso positivo** é o erro grave: o motor aprova um computador para um jogo que ele não roda. Nenhum ocorreu.
- **Falso negativo** reprova a mais; **pendente a mais** pede conferência a mais. Os dois são erros na direção segura.
- O esperado de cada caso foi escrito a partir do texto de requisitos da Steam e de relações de desempenho amplamente documentadas, ou de regras determinísticas, antes de rodar o motor (detalhes no relatório de 10/11/2026). Os esperados não mudaram nesta rodada; mudaram a curadoria e o motor.

## Resultado

22 de 22 casos corretos; 0 divergências conhecidas (documentadas no arquivo de casos); 0 inesperadas. Falsos positivos: 0.

| Resultado | Casos |
| --- | ---: |
| Acertou | 22 |
| Falso positivo (aprovou o que deveria reprovar) | 0 |
| Falso negativo (reprovou o que deveria aprovar) | 0 |
| Decidiu onde o esperado era pendência | 0 |
| Ficou pendente onde o esperado era uma decisão | 0 |
| Veredito certo, mas as verificações por peça divergem | 0 |

| Tipo de caso | Corretos | Total |
| --- | ---: | ---: |
| hardware_gap | 14 | 14 |
| policy | 4 | 4 |
| rule | 4 | 4 |

| Caso | Jogo | Nível | Esperado | Obtido | Resultado |
| --- | --- | --- | --- | --- | --- |
| low-cyberpunk-min | Cyberpunk 2077 | minimum | incompatible | incompatible | ok |
| low-rdr2-min | Red Dead Redemption 2 | minimum | incompatible | incompatible | ok |
| low-cs2-min | Counter-Strike 2 | minimum | incompatible | incompatible | ok |
| low-stardew-min | Stardew Valley | minimum | compatible | compatible | ok |
| low-hades-min | Hades | minimum | compatible | compatible | ok |
| gtx1050ti-cyberpunk-rec | Cyberpunk 2077 | recommended | incompatible | incompatible | ok |
| gtx1050ti-eldenring-rec | ELDEN RING | recommended | incompatible | incompatible | ok |
| gtx1050ti-factorio-min | Factorio | minimum | compatible | compatible | ok |
| gtx1050ti-skyrim-min | The Elder Scrolls V: Skyrim Special Edition | minimum | compatible | compatible | ok |
| rtx3060-bg3-rec | Baldur's Gate 3 | recommended | compatible | compatible | ok |
| top-rdr2-rec | Red Dead Redemption 2 | recommended | compatible | compatible | ok |
| top-eldenring-rec | ELDEN RING | recommended | compatible | compatible | ok |
| top-bg3-rec | Baldur's Gate 3 | recommended | compatible | compatible | ok |
| top-witcher3-rec | The Witcher 3: Wild Hunt — Remastered | recommended | compatible | compatible | ok |
| rtx3060-dd2-rec-win11 | Dragon's Dogma 2 | recommended | compatible | compatible | ok |
| rtx3060-dd2-min-win10 | Dragon's Dogma 2 | minimum | incompatible | incompatible | ok |
| rtx3060-witcher3-min-win10 | The Witcher 3: Wild Hunt — Remastered | minimum | incompatible | incompatible | ok |
| top-overcooked2-min | Overcooked! 2 | minimum | compatible | compatible | ok |
| top-re2-rec | Resident Evil 2 | recommended | needs_review | needs_review | ok |
| top-re2-min | Resident Evil 2 | minimum | compatible | compatible | ok |
| top-hat-in-time-min | A Hat in Time | minimum | needs_review | needs_review | ok |
| top-unpacking-min | Unpacking | minimum | needs_review | needs_review | ok |


## Correções desta rodada

1. **Referências genéricas no nível do mínimo literal (Stardew Valley, Hades).** A curadoria de 31/10/2026 usava peças acima do que a Steam pede. Agora a referência é uma peça que cumpre exatamente o texto publicado:

   | Jogo | Requisito mínimo (Steam) | Antes | Agora |
   | --- | --- | --- | --- |
   | Stardew Valley | 256 mb video memory, shader model 3.0+ | GeForce GTS 450 (classe 3) | GeForce 7600 256MB (classe 1) |
   | Hades | Dual Core 2.4 GHz | Core i3-3240 (classe 25) | Core 2 Duo E6600 (classe 5) |
   | Hades | 1GB VRAM / DirectX 10+ support | GeForce GTS 450 (classe 3) | GeForce GT 240 1GB (classe 2) |

   O catálogo processado (`games_manual_v1.json`) foi atualizado reaplicando a curadoria aos blocos já processados, sem nova coleta da Steam; só esses dois blocos mudaram. As referências recomendadas de Hades (Core i3-4130, GTX 750 Ti 2GB) não foram alteradas.

2. **`windows_check` reconhece grafias abreviadas ou com erro.** "WIN7-64 bit" e "Win7 -64 bit" (Overcooked! 2) e "Window 10 64-bit +" (Dead Space) passam a ser lidos como Windows 7 e Windows 10. Nenhum bloco de requisitos do catálogo fica mais com o sistema operacional não identificado. Continuam pendentes de propósito os textos com restrição ("64-bit versions only", Anno 1800), com build específica na mesma versão, ou vazios (Baba Is You). A referência TypeScript congelada em `frontend/tests/reference/` não foi alterada; o contrato de paridade (`test_engine_parity.py`) continua passando, porque nenhum caso congelado usa essas grafias.

## Limites

- 22 casos são uma amostra, não uma prova de que o motor está certo em geral. 15 jogos e 4 computadores.
- Os casos validam a aplicação correta dos requisitos publicados. Não provam que o jogo roda a certo FPS.
- As notas do índice são ordinais e curadas; a verificação confirma a coerência delas com relações conhecidas, não é uma medição.
- Baixar as referências de Stardew Valley e Hades aproxima o motor do texto publicado, mas o texto "256 MB, shader model 3.0" continua sendo um mínimo do desenvolvedor, não um teste de desempenho.
