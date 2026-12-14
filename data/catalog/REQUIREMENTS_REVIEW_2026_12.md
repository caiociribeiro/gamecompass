# Requisitos sem nota e estimativas, 14/12/2026

Pendência 16. Decisões aprovadas pelo usuário em 14/12/2026: (1) placa citada sem a memória usa a versão mais forte do catálogo; (2) requisito com alternativas fora do catálogo usa só as reconhecidas; (3) nomes errados ou inexistentes viram apelido documentado; (4) descrição por série usa o modelo mais fraco da série no catálogo; (5) auditoria das estimativas existentes. Tudo o que vem das decisões 1, 2 e 4 é **estimativa** (aparece como "Comparação por referência manual") e está em `requirements_curation.json` com a nota "Pendência 16". **Revisão montada por Claude; precisa da aprovação de quem mantém o catálogo.**

## Resultado

- **Mínimo comparável no Windows:** 120 de 120 jogos (antes, 112). Os 8 que faltavam: Total War: WARHAMMER III, Overcooked! 2, Raft, Firewatch, Call of Duty, Battlefield 6, Marvel Rivals e Rust.
- **Jogos com alguma estimativa:** 91 (antes, 69). Subiu porque as decisões 1, 2 e 4 transformam requisitos **pendentes** em **estimados**; nenhum requisito que já era exato virou estimativa.
- **Vereditos nos 4 computadores dos casos de ouro:** 78 mudanças, todas de "validação pendente" para um veredito (47 para "atende", 31 para "não atende"). Nenhum veredito se inverteu.
- **Casos de ouro:** um caso de política mudou de gabarito: `top-re2-rec` (Resident Evil 2, recomendado, computador TOP) esperava "pendente" justamente pela regra antiga da memória omitida; com a decisão 1 passa a esperar "atende". Os outros 21 continuam iguais.
- **Fica pendente:** recomendado de processador do Path of Exile 2 ("Intel Core i5-10500 / AMD Ryzen 5 3700X"): nenhum dos dois está no catálogo, e o "Ryzen 5 3700X" não existe (o 3700X é Ryzen 7).

## Auditoria das estimativas antigas (decisão 5)

- Stardew Valley e Hades já usam referências no nível do mínimo literal (Core 2 Duo E6600, GeForce 7600, GT 240); o problema registrado no estado do projeto foi corrigido na rodada dos casos de ouro.
- 70 regras antigas citam modelos, mas quase todas pela mesma razão da decisão 1 (modelo sem a memória, como "GTX 1060 or RX 580" ou "Arc A770"). Pela política de apelidos, continuam estimativas.
- 2 regras ficaram redundantes com os apelidos novos (o texto já é reconhecido sem elas) e saíram.
- 52 regras são de jogos que saíram da seleção em trocas anteriores; ficam guardadas para quando voltarem e não contam nas estimativas.

## Apelidos novos (decisão 3): 23

Grafias da Steam para modelos que existem no catálogo com uma só versão. Dois corrigem nomes que não existem: "GeForce GTX 630" (a placa é a GT 630) e "Intel Core i3-8350" (o processador é o i3-8350K), que saiu da lista de nomes que ficam pendentes em `test_alias_policy.py`.

| Tipo | Texto da Steam | Modelo do catálogo |
| --- | --- | --- |
| GPU | GeForce GTX 630 | NVIDIA GeForce GT 630 |
| CPU | Intel Core i3-8350 | Intel Core i3-8350K |
| CPU | AMD R5 1600X | AMD Ryzen 5 1600X |
| CPU | AMD Ryzen R5 1600X | AMD Ryzen 5 1600X |
| GPU | Nvidia RTX 3060Ti | NVIDIA GeForce RTX 3060 Ti 8GB |
| GPU | AMD Radeon RX 6700-XT | AMD Radeon RX 6700 XT 12GB |
| GPU | RTX2070 | NVIDIA GeForce RTX 2070 8GB |
| GPU | Radeon RX 5700XT | AMD Radeon RX 5700 XT |
| GPU | AMD RX 5700-XT | AMD Radeon RX 5700 XT |
| GPU | AMD Radeon RX Vega-56 8GB | AMD Radeon RX Vega 56 8GB |
| GPU | ATI Radeon™ RX 5600XT | AMD Radeon RX 5600 XT 6GB |
| CPU | AMD Ryzen 5 3600 processor | AMD Ryzen 5 3600 |
| GPU | AMD 6600 XT, with a minimum of 8GB of VRAM | AMD Radeon RX 6600 XT 8GB |
| GPU | NVIDIA GeForce GTX 1660, 6 GB | NVIDIA GeForce GTX 1660 6GB |
| GPU | AMD Radeon RX Vega 56, 8 GB | AMD Radeon RX Vega 56 8GB |
| GPU | Intel Arc A580, 8GB | Intel Arc A580 8GB |
| GPU | NVIDIA RTX 2070 Super (req. 6GB VRAM) | NVIDIA GeForce RTX 2070 SUPER 8GB |
| GPU | AMD Radeon RX 6700 XT (req. 6GB VRAM) | AMD Radeon RX 6700 XT 12GB |
| CPU | Intel i7-8700 (3.7 GHz 6 Core) | Intel Core i7-8700 |
| CPU | AMD Ryzen 7 2700X (3.7 GHz 8 Core) | AMD Ryzen 7 2700X |
| CPU | Processor Intel® Core™ i5 2400 3.4 GHz | Intel Core i5-2400 |
| GPU | DX11 Compatible GeForce 760 | NVIDIA GeForce GTX 760 2GB |
| GPU | AMD R9 390 8GB Memory 8 GB RAM | AMD Radeon R9 390 8GB |

## Placa sem a memória (decisão 1): 23 regras

| Jogo | Nível | Tipo | Texto da Steam | Referência | Motivo |
| --- | --- | --- | --- | --- | --- |
| Metro Exodus | recomendado | GPU | GeForce GTX 1070 / GeForce RTX 2060 / AMD RX VEGA 56 | NVIDIA GeForce GTX 1070 8GB; NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX Vega 56 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("GeForce RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| Rocket League® | recomendado | GPU | NVIDIA GeForce GTX 1060, AMD Radeon RX 470, or better | NVIDIA GeForce GTX 1060 6GB; AMD Radeon RX 470 4GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce GTX 1060" → NVIDIA GeForce GTX 1060 6GB). |
| Ghost of Tsushima DIRECTOR'S CUT | recomendado | GPU | NVIDIA GeForce RTX 2060 or AMD Radeon RX 5600 XT | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 5600 XT 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| Kingdom Come: Deliverance | recomendado | GPU | Nvidia GPU GeForce GTX 1060, AMD GPU Radeon RX 580 | NVIDIA GeForce GTX 1060 6GB; AMD Radeon RX 580 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("Nvidia GPU GeForce GTX 1060" → NVIDIA GeForce GTX 1060 6GB; "AMD GPU Radeon RX 580" → AMD Radeon RX 580 8GB). |
| HELLDIVERS™ 2 | recomendado | GPU | NVIDIA GeForce RTX 2060 or AMD Radeon RX 6600XT | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 6600 XT 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| Apex Legends™ | recomendado | GPU | AMD Radeon™ R9 290, NVIDIA GeForce® GTX 970 | AMD Radeon R9 290 4GB; NVIDIA GeForce GTX 970 | placa citada sem a memória; usamos a versão mais forte do catálogo ("AMD Radeon™ R9 290" → AMD Radeon R9 290 4GB). |
| Call of Duty® | recomendado | GPU | AMD Radeon™ RX 6600XT ou NVIDIA® GeForce® RTX 3060 ou Intel® Arc™ B580 | AMD Radeon RX 6600 XT 8GB; NVIDIA GeForce RTX 3060 12GB; Intel Arc B580 12GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA® GeForce® RTX 3060" → NVIDIA GeForce RTX 3060 12GB). |
| Battlefield™ 6 | mínimo | GPU | Nvidia RTX 2060, AMD Radeon RX 5600 XT 6GB, Intel Arc A380 | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 5600 XT 6GB; Intel Arc A380 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("Nvidia RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| Destiny 2 | recomendado | GPU | NVIDIA® GeForce® GTX 970 4GB or GTX 1060 6GB / AMD R9 390 8GB Memory 8 GB RAM | NVIDIA GeForce GTX 970; NVIDIA GeForce GTX 1060 6GB; AMD Radeon R9 390 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA® GeForce® GTX 970 4GB" → NVIDIA GeForce GTX 970). |
| Marvel Rivals | mínimo | GPU | NVIDIA GeForce GTX 1060 / AMD RX 580 / Intel Arc A380 | NVIDIA GeForce GTX 1060 6GB; AMD Radeon RX 580 8GB; Intel Arc A380 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce GTX 1060" → NVIDIA GeForce GTX 1060 6GB; "AMD RX 580" → AMD Radeon RX 580 8GB). |
| Rust | mínimo | GPU | AMD Radeon RX 470, NVIDIA GeForce GTX 1060, Intel® Arc™ A580 | AMD Radeon RX 470 4GB; NVIDIA GeForce GTX 1060 6GB; Intel Arc A580 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce GTX 1060" → NVIDIA GeForce GTX 1060 6GB). |
| Rust | recomendado | GPU | AMD Radeon RX 6600XT, NVIDIA GeForce RTX 3060, Intel Arc B580 | AMD Radeon RX 6600 XT 8GB; NVIDIA GeForce RTX 3060 12GB; Intel Arc B580 12GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce RTX 3060" → NVIDIA GeForce RTX 3060 12GB). |
| Palworld | recomendado | GPU | GeForce RTX 3060 Ti / Radeon RX 6700 XT | NVIDIA GeForce RTX 3060 Ti 8GB; AMD Radeon RX 6700 XT 12GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("GeForce RTX 3060 Ti" → NVIDIA GeForce RTX 3060 Ti 8GB). |
| Phasmophobia | recomendado | GPU | NVIDIA RTX 2060 / AMD Radeon RX 5700 | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 5700 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| DayZ | recomendado | GPU | NVIDIA GeForce GTX 1060 or AMD RX 580 | NVIDIA GeForce GTX 1060 6GB; AMD Radeon RX 580 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce GTX 1060" → NVIDIA GeForce GTX 1060 6GB; "AMD RX 580" → AMD Radeon RX 580 8GB). |
| Black Myth: Wukong | recomendado | GPU | NVIDIA GeForce RTX 2060 / AMD Radeon RX 5700 XT / INTEL Arc A750 | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 5700 XT; Intel Arc A750 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce RTX 2060" → NVIDIA GeForce RTX 2060 6GB). |
| Monster Hunter Wilds | recomendado | GPU | NVIDIA® GeForce® RTX 2060 Super(VRAM 8GB) or AMD Radeon™ RX 6600(VRAM 8GB) | NVIDIA GeForce RTX 2060 SUPER; AMD Radeon RX 6600 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA® GeForce® RTX 2060 Super(VRAM 8GB)" → NVIDIA GeForce RTX 2060 SUPER). |
| Mount & Blade II: Bannerlord | recomendado | GPU | NVIDIA® GeForce® GTX 1060 3GB / AMD Radeon™ RX 580 | NVIDIA GeForce GTX 1060 3GB; AMD Radeon RX 580 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("AMD Radeon™ RX 580" → AMD Radeon RX 580 8GB). |
| Path of Exile 2 | recomendado | GPU | NVIDIA® GeForce® RTX 2060, Intel® Arc™ A770, or ATI Radeon™ RX 5600XT | NVIDIA GeForce RTX 2060 6GB; Intel Arc A770 8GB; AMD Radeon RX 5600 XT 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA® GeForce® RTX 2060" → NVIDIA GeForce RTX 2060 6GB; "Intel® Arc™ A770" → Intel Arc A770 8GB). |
| Starfield | recomendado | GPU | AMD Radeon RX 6800 XT, NVIDIA GeForce RTX 2080 | AMD Radeon RX 6800 XT 16GB; NVIDIA GeForce RTX 2080 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("AMD Radeon RX 6800 XT" → AMD Radeon RX 6800 XT 16GB; "NVIDIA GeForce RTX 2080" → NVIDIA GeForce RTX 2080 8GB). |
| EA SPORTS FC™ 26 | recomendado | GPU | AMD RX 5600 XT or Nvidia GTX 1660 | AMD Radeon RX 5600 XT 6GB; NVIDIA GeForce GTX 1660 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("Nvidia GTX 1660" → NVIDIA GeForce GTX 1660 6GB). |
| Hades II | recomendado | GPU | GeForce RTX 2060, Radeon RX 5600 XT, or Intel Arc A580 | NVIDIA GeForce RTX 2060 6GB; AMD Radeon RX 5600 XT 6GB; Intel Arc A580 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("GeForce RTX 2060" → NVIDIA GeForce RTX 2060 6GB; "Radeon RX 5600 XT" → AMD Radeon RX 5600 XT 6GB). |
| Enshrouded | recomendado | GPU | NVIDIA RTX 2070 Super (req. 6GB VRAM) / AMD Radeon RX 6700 XT (req. 6GB VRAM) / Intel ARC A770 | NVIDIA GeForce RTX 2070 SUPER 8GB; AMD Radeon RX 6700 XT 12GB; Intel Arc A770 8GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("Intel ARC A770" → Intel Arc A770 8GB). |

## Alternativas parciais (decisão 2): 15 regras

| Jogo | Nível | Tipo | Texto da Steam | Referência | Motivo |
| --- | --- | --- | --- | --- | --- |
| Monster Hunter: World | recomendado | CPU | Intel Core i7-3770 / Intel Core i3-8350 / Intel Core i3-9350F / AMD Ryzen 5 1500X / AMD Ryzen 5 3400G | Intel Core i7-3770; Intel Core i3-8350K; AMD Ryzen 5 1500X; AMD Ryzen 5 3400G | alternativas fora do catálogo ("Intel Core i3-9350F"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Resident Evil 2 | recomendado | GPU | NVIDIA® GeForce® GTX 1060 or AMD Radeon™ RX 480 with 3GB VRAM | NVIDIA GeForce GTX 1060 6GB | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA® GeForce® GTX 1060" → NVIDIA GeForce GTX 1060 6GB); alternativas fora do catálogo ("AMD Radeon™ RX 480 with 3GB VRAM"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Overcooked! 2 | recomendado | GPU | Nvidia GeForce GTX 650 / Radeon HD 7510 | NVIDIA GeForce GTX 650 | alternativas fora do catálogo ("Radeon HD 7510"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Call of Duty® | mínimo | GPU | AMD Radeon™ RX 470, NVIDIA® GeForce® GTX 970 / 1060 ou Intel® Arc™ A580 | AMD Radeon RX 470 4GB; NVIDIA GeForce GTX 970; Intel Arc A580 8GB | alternativas fora do catálogo ("1060"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Dead by Daylight | recomendado | GPU | DX11 Compatible GeForce 760 or AMD HD 8800 or higher with 4GB of RAM | NVIDIA GeForce GTX 760 2GB | alternativas fora do catálogo ("AMD HD 8800 or higher with 4GB of RAM"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Destiny 2 | recomendado | CPU | Processor Intel® Core™ i5 2400 3.4 GHz or i5 7400 3.5 GHz / AMD Ryzen R5 1600X 3.6 GHz | Intel Core i5-2400; AMD Ryzen 5 1600X | alternativas fora do catálogo ("i5 7400 3.5 GHz"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Marvel Rivals | recomendado | GPU | NVIDIA GeForce RTX 2060 (Super) / AMD RX 5700-XT / Intel Arc A750 | AMD Radeon RX 5700 XT; Intel Arc A750 8GB | alternativas fora do catálogo ("NVIDIA GeForce RTX 2060 (Super)"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| ARC Raiders | recomendado | GPU | NVIDIA GeForce RTX 2070 or AMD Radeon RX 5700 XT or Intel Arc B570 | NVIDIA GeForce RTX 2070 8GB; AMD Radeon RX 5700 XT | placa citada sem a memória; usamos a versão mais forte do catálogo ("NVIDIA GeForce RTX 2070" → NVIDIA GeForce RTX 2070 8GB); alternativas fora do catálogo ("Intel Arc B570"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Black Myth: Wukong | recomendado | CPU | Intel Core i7-9700 / AMD Ryzen 5 5500 | AMD Ryzen 5 5500 | alternativas fora do catálogo ("Intel Core i7-9700"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Monster Hunter Wilds | recomendado | CPU | Intel® Core™ i5-10400 or Intel® Core™ i3-12100 or AMD Ryzen™ 5 3600 | Intel Core i5-10400; AMD Ryzen 5 3600 | alternativas fora do catálogo ("Intel® Core™ i3-12100"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| ELDEN RING NIGHTREIGN | recomendado | CPU | Intel Core i5-11500 / AMD RYZEN 5 5600 | AMD Ryzen 5 5600 | alternativas fora do catálogo ("Intel Core i5-11500"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Hearts of Iron IV | recomendado | CPU | Intel® Core™ i5 2500K \| AMD® Ryzen 3 2200G | Intel Core i5-2500K | alternativas fora do catálogo ("AMD® Ryzen 3 2200G"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Hearts of Iron IV | recomendado | GPU | Nvidia® GeForce™ GTX 570 (1.28GB) \| AMD® Radeon™ HD 7970 (3GB) \| Intel Iris Xe G7 (Tiger Lake) | AMD Radeon HD 7970 | placa citada sem a memória; usamos a versão mais forte do catálogo ("AMD® Radeon™ HD 7970 (3GB)" → AMD Radeon HD 7970); alternativas fora do catálogo ("Nvidia® GeForce™ GTX 570 (1.28GB)"; "Intel Iris Xe G7 (Tiger Lake)"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Phantom Blade Zero | recomendado | CPU | Intel Core i5-10600K / AMD Ryzen 5 5600X | AMD Ryzen 5 5600X | alternativas fora do catálogo ("Intel Core i5-10600K"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |
| Starfield | recomendado | CPU | AMD Ryzen 5 3600X, Intel i5-10600K | AMD Ryzen 5 3600X | alternativas fora do catálogo ("Intel i5-10600K"); a nota usa só as reconhecidas, o que pode deixar o requisito mais exigente, nunca menos. |

## Séries e descrições genéricas (decisão 4): 14 regras

| Jogo | Nível | Tipo | Texto da Steam | Referência | Motivo |
| --- | --- | --- | --- | --- | --- |
| Assetto Corsa | recomendado | CPU | AMD Six-Core CPU, Intel Quad-Core CPU | Intel Core 2 Quad Q6600; AMD FX-6100 | a Steam pede "AMD Six-Core / Intel Quad-Core"; usamos o processador mais fraco de cada descrição no catálogo (Core 2 Quad Q6600 e FX-6100). |
| Total War: WARHAMMER III | mínimo | CPU | Intel i3/Ryzen 3 series | Intel Core i3-530; AMD Ryzen 3 1200 | a Steam pede "Intel i3 / Ryzen 3 series" sem geração; usamos o mais fraco de cada série no catálogo (Core i3-530 e Ryzen 3 1200). |
| Total War: WARHAMMER III | mínimo | GPU | Nvidia GTX 900/AMD RX 400 series \| Intel Iris Xe Graphics | NVIDIA GeForce GTX 950 2GB; AMD Radeon RX 460; Intel Iris Xe Graphics 80EU | a Steam pede "GTX 900 / RX 400 series / Iris Xe"; usamos a mais fraca de cada série no catálogo (GTX 950, RX 460 e Iris Xe 80EU). |
| Total War: WARHAMMER III | recomendado | CPU | Intel i5/Ryzen 5 series | Intel Core i5-650; AMD Ryzen 5 1400 | a Steam pede "Intel i5 / Ryzen 5 series" sem geração; usamos o mais fraco de cada série no catálogo (Core i5-650 e Ryzen 5 1400). |
| Kerbal Space Program | recomendado | CPU | Core i5 | Intel Core i5-650 | a Steam pede "Core i5" sem geração; usamos o Core i5 mais fraco do catálogo. |
| Raft | mínimo | CPU | Intel Core i5 2.6GHz or similar | Intel Core i5-750 | a Steam pede "Intel Core i5 2.6GHz"; o Core i5-750 (2,66 GHz) é o Core i5 mais fraco do catálogo com essa frequência. |
| Raft | mínimo | GPU | GeForce GTX 700 series or similar | NVIDIA GeForce GTX 750 1GB | a Steam pede "GeForce GTX 700 series"; usamos a mais fraca da série no catálogo. |
| Raft | recomendado | GPU | GeForce GTX 1050 series or similar | NVIDIA GeForce GTX 1050 2GB | a Steam pede "GeForce GTX 1050 series"; usamos a mais fraca da série no catálogo. |
| Firewatch | mínimo | CPU | Intel Core i3 2.00 GHz or AMD equivalent | Intel Core i3-380M | a Steam pede "Intel Core i3 2.00 GHz or AMD equivalent"; um Core i3 de 2 GHz é de notebook, e o Core i3-380M é o mais fraco do catálogo. |
| Apex Legends™ | recomendado | CPU | Ryzen 5 CPU or Equivalent | AMD Ryzen 5 1400 | a Steam pede "Ryzen 5 CPU" sem geração; usamos o Ryzen 5 mais fraco do catálogo. |
| Hunt: Showdown 1896 | recomendado | CPU | Intel CPU 8th Gen 8700 / AMD Ryzen 5 2700 | Intel Core i7-8700 | a Steam pede "Intel CPU 8th Gen 8700 / AMD Ryzen 5 2700"; o 8700 é o Core i7-8700, e o "Ryzen 5 2700" não existe (há o Ryzen 5 2600 e o Ryzen 7 2700), então usamos só o reconhecível. |
| Sea of Thieves: 2026 Edition | recomendado | CPU | Intel i7 4790 @4Ghz - AMD Ryzen 5 1600 @3.6Ghz | Intel Core i7-4790; AMD Ryzen 5 1600 | a Steam separa as alternativas com hífen ("i7 4790 - Ryzen 5 1600"), que o leitor não divide; as duas estão no catálogo. |
| Sea of Thieves: 2026 Edition | recomendado | GPU | Nvidia Geforce GTX 1080ti - AMD Radeon Rx Vega 64 - Intel A750 | NVIDIA GeForce GTX 1080 Ti; AMD Radeon RX Vega 64 8GB; Intel Arc A750 8GB | a Steam separa as alternativas com hífen ("GTX 1080ti - Vega 64 - A750"), que o leitor não divide; as três estão no catálogo. |
| Hades II | recomendado | CPU | Quad Core 2.4ghz | Intel Core 2 Quad Q6600 | a Steam pede "Quad Core 2.4ghz"; o Core 2 Quad Q6600 (2,4 GHz) é o quad-core mais fraco do catálogo com essa frequência. |

## Vereditos que mudaram

Computadores dos casos de ouro (`data/evaluation/gold_cases.json`): LOW (Core 2 Duo E8400, GT 1030, 4 GB), GTX1050TI (Ryzen 5 3600, GTX 1050 Ti, 16 GB), RTX3060 (Ryzen 5 3600, RTX 3060, 16 GB) e TOP (Ryzen 7 5800X3D, RTX 4080, 32 GB). "pendente" é "validação pendente".

| Computador | Jogo | Nível | Antes | Depois |
| --- | --- | --- | --- | --- |
| GTX1050TI | ARC Raiders | recomendado | pendente | não atende |
| GTX1050TI | Apex Legends™ | recomendado | pendente | não atende |
| RTX3060 | Apex Legends™ | recomendado | pendente | atende |
| TOP | Apex Legends™ | recomendado | pendente | atende |
| RTX3060 | Assetto Corsa | recomendado | pendente | atende |
| TOP | Assetto Corsa | recomendado | pendente | atende |
| GTX1050TI | Battlefield™ 6 | mínimo | pendente | não atende |
| RTX3060 | Battlefield™ 6 | recomendado | pendente | não atende |
| GTX1050TI | Black Myth: Wukong | recomendado | pendente | não atende |
| RTX3060 | Black Myth: Wukong | recomendado | pendente | não atende |
| GTX1050TI | Call of Duty® | mínimo | pendente | não atende |
| GTX1050TI | DayZ | recomendado | pendente | não atende |
| RTX3060 | DayZ | recomendado | pendente | atende |
| TOP | DayZ | recomendado | pendente | atende |
| GTX1050TI | Dead by Daylight | recomendado | pendente | atende |
| RTX3060 | Dead by Daylight | recomendado | pendente | atende |
| TOP | Dead by Daylight | recomendado | pendente | atende |
| GTX1050TI | Destiny 2 | recomendado | pendente | não atende |
| RTX3060 | Destiny 2 | recomendado | pendente | atende |
| TOP | Destiny 2 | recomendado | pendente | atende |
| GTX1050TI | EA SPORTS FC™ 26 | recomendado | pendente | não atende |
| RTX3060 | ELDEN RING NIGHTREIGN | recomendado | pendente | não atende |
| GTX1050TI | Enshrouded | recomendado | pendente | não atende |
| RTX3060 | Enshrouded | recomendado | pendente | não atende |
| TOP | Enshrouded | recomendado | pendente | atende |
| GTX1050TI | Firewatch | mínimo | pendente | atende |
| RTX3060 | Firewatch | mínimo | pendente | atende |
| TOP | Firewatch | mínimo | pendente | atende |
| GTX1050TI | Ghost of Tsushima DIRECTOR'S CUT | recomendado | pendente | não atende |
| GTX1050TI | HELLDIVERS™ 2 | recomendado | pendente | não atende |
| GTX1050TI | Hades II | recomendado | pendente | não atende |
| RTX3060 | Hades II | recomendado | pendente | atende |
| TOP | Hades II | recomendado | pendente | atende |
| GTX1050TI | Hearts of Iron IV | recomendado | pendente | atende |
| RTX3060 | Hearts of Iron IV | recomendado | pendente | atende |
| TOP | Hearts of Iron IV | recomendado | pendente | atende |
| RTX3060 | Hunt: Showdown 1896 | recomendado | pendente | atende |
| TOP | Hunt: Showdown 1896 | recomendado | pendente | atende |
| GTX1050TI | Kerbal Space Program | recomendado | pendente | atende |
| RTX3060 | Kerbal Space Program | recomendado | pendente | atende |
| TOP | Kerbal Space Program | recomendado | pendente | atende |
| GTX1050TI | Kingdom Come: Deliverance | recomendado | pendente | não atende |
| RTX3060 | Kingdom Come: Deliverance | recomendado | pendente | atende |
| TOP | Kingdom Come: Deliverance | recomendado | pendente | atende |
| GTX1050TI | Marvel Rivals | mínimo | pendente | não atende |
| GTX1050TI | Marvel Rivals | recomendado | pendente | não atende |
| GTX1050TI | Metro Exodus | recomendado | pendente | não atende |
| GTX1050TI | Monster Hunter Wilds | recomendado | pendente | não atende |
| GTX1050TI | Mount & Blade II: Bannerlord | recomendado | pendente | não atende |
| GTX1050TI | Path of Exile 2 | recomendado | pendente | não atende |
| GTX1050TI | Phasmophobia | recomendado | pendente | não atende |
| GTX1050TI | Raft | mínimo | pendente | atende |
| GTX1050TI | Raft | recomendado | pendente | atende |
| RTX3060 | Raft | mínimo | pendente | atende |
| RTX3060 | Raft | recomendado | pendente | atende |
| TOP | Raft | mínimo | pendente | atende |
| TOP | Raft | recomendado | pendente | atende |
| GTX1050TI | Resident Evil 2 | recomendado | pendente | não atende |
| RTX3060 | Resident Evil 2 | recomendado | pendente | atende |
| TOP | Resident Evil 2 | recomendado | pendente | atende |
| GTX1050TI | Rocket League® | recomendado | pendente | não atende |
| GTX1050TI | Sea of Thieves: 2026 Edition | recomendado | pendente | não atende |
| RTX3060 | Sea of Thieves: 2026 Edition | recomendado | pendente | atende |
| TOP | Sea of Thieves: 2026 Edition | recomendado | pendente | atende |
| GTX1050TI | Starfield | recomendado | pendente | não atende |
| RTX3060 | Starfield | recomendado | pendente | não atende |
| TOP | Starfield | recomendado | pendente | atende |
| GTX1050TI | Street Fighter™ 6 | recomendado | pendente | não atende |
| RTX3060 | Street Fighter™ 6 | recomendado | pendente | atende |
| TOP | Street Fighter™ 6 | recomendado | pendente | atende |
| GTX1050TI | The Outlast Trials | recomendado | pendente | não atende |
| RTX3060 | The Outlast Trials | recomendado | pendente | atende |
| TOP | The Outlast Trials | recomendado | pendente | atende |
| GTX1050TI | Total War: WARHAMMER III | mínimo | pendente | atende |
| RTX3060 | Total War: WARHAMMER III | mínimo | pendente | atende |
| RTX3060 | Total War: WARHAMMER III | recomendado | pendente | atende |
| TOP | Total War: WARHAMMER III | mínimo | pendente | atende |
| TOP | Total War: WARHAMMER III | recomendado | pendente | atende |
