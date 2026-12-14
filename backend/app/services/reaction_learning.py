"""rules_v2: aprende com as reações quais gêneros e temáticas a pessoa prefere, por cima do rules_v1.

O rules_v1 continua intacto: curtidas viram âncoras extras e não curtidos somem da lista. Aqui, a partir de
MIN_REACTIONS reações, cada gênero e temática dos jogos avaliados ganha uma nota de -1 a +1:

    excesso = (curtidas com a faceta - curtidas x frequência no catálogo)
              - (não curtidas com a faceta - não curtidas x frequência no catálogo)
    nota = excesso / (total de reações + PRIOR)

A frequência no catálogo desconta o acaso: Ação está em dois terços dos jogos, então curtir jogos de Ação não diz
nada sobre o gosto da pessoa; Terror é raro, então três curtidas com Terror dizem muito. Sem esse desconto, as
facetas mais comuns subiam quase o catálogo inteiro (medido com dados reais: a lista passou de 37 para 84 jogos
com três curtidas de terror). PRIOR funciona como reações neutras imaginárias: com poucos dados, as notas ficam
perto de zero.

A afinidade de um jogo muda pela soma das notas das facetas dele que aparecem nas reações, vezes MAX_SHIFT, com
teto de MAX_SHIFT pontos para cima ou para baixo. A soma (e não a média) deixa um jogo com várias coisas que a pessoa
curte subir mais que um com uma só. Jogos em que a pessoa já reagiu não são ajustados, para não se reforçarem.
Sem aprendizado (menos de MIN_REACTIONS reações), o resultado é idêntico ao rules_v1.
"""

from functools import lru_cache
import json
import math

from .affinity import content_affinity, key
from .hardware import ROOT

ENGINE_VERSION = 'rules_v2'
MIN_REACTIONS = 3
MAX_SHIFT = 15
PRIOR = 2
MAX_REACTIONS = 30  # só as reações mais recentes entram no aprendizado
MIN_SCORE = 0.01  # notas menores que isso são ruído de arredondamento
CATALOG_PATH = ROOT / 'data/catalog/games_manual_v1.json'


def facets(game):
    """Gêneros e, quando classificadas, temáticas do jogo, sem repetir."""
    names = list(game.get('genres') or [])
    if game.get('themes_status') == 'classified':
        names += list(game.get('themes') or [])
    return list({key(name): name.strip() for name in names}.values())


@lru_cache(maxsize=1)
def catalog_prevalence(path=CATALOG_PATH):
    """Fração dos jogos do catálogo versionado que tem cada gênero ou temática. Lida uma vez por processo."""
    try:
        games = json.loads(path.read_text(encoding='utf-8-sig'))['games']
    except (OSError, ValueError, KeyError):
        return {}
    counts = {}
    for game in games:
        for name in facets({**game, 'themes_status': 'classified'}):
            counts[key(name)] = counts.get(key(name), 0) + 1
    return {facet: count / len(games) for facet, count in counts.items()} if games else {}


def learn(liked_games, disliked_games, prevalence=None):
    """Notas por faceta a partir das reações, ou None com menos de MIN_REACTIONS reações."""
    total = len(liked_games) + len(disliked_games)
    if total < MIN_REACTIONS:
        return None
    if prevalence is None:
        prevalence = catalog_prevalence()
    counts = {}
    for games, sign in ((liked_games, 1), (disliked_games, -1)):
        for game in games:
            for name in facets(game):
                entry = counts.setdefault(key(name), {'label': name, 'surplus': 0.0})
                entry['surplus'] += sign
    balance = len(liked_games) - len(disliked_games)
    notes = {}
    for facet, entry in counts.items():
        # Desconta o que se esperaria por acaso: a frequência da faceta no catálogo vezes o saldo de reações.
        score = (entry['surplus'] - balance * prevalence.get(facet, 0.0)) / (total + PRIOR)
        if abs(score) >= MIN_SCORE:
            notes[facet] = {'label': entry['label'], 'score': max(-1.0, min(1.0, score))}
    return {'facets': notes, 'reactions': total,
            'reacted': sorted({game['id'] for game in [*liked_games, *disliked_games]})}


def shift(learning, game):
    """Pontos a somar na afinidade do jogo e as facetas que explicam o ajuste."""
    if not learning or game['id'] in learning['reacted']:
        return 0, []
    found = [learning['facets'][key(name)] for name in facets(game) if key(name) in learning['facets']]
    raw = MAX_SHIFT * sum(note['score'] for note in found)
    points = max(-MAX_SHIFT, min(MAX_SHIFT, math.floor(raw + 0.5)))
    if not points:
        return 0, []
    same_sign = [note for note in found if note['score'] * points > 0]
    same_sign.sort(key=lambda note: (-abs(note['score']), note['label']))
    return points, [note['label'] for note in same_sign[:3]]


def explain(points, labels):
    names = ', '.join(labels)
    if points > 0:
        return f"Subiu {points} {'ponto' if points == 1 else 'pontos'} porque você curtiu jogos com {names}."
    return f"Desceu {-points} {'ponto' if points == -1 else 'pontos'} porque você não curtiu jogos com {names}."


def learned_affinity(user, game, affinity_anchors):
    """content_affinity do rules_v1 mais o ajuste aprendido. Sem `learning` no usuário, igual ao rules_v1."""
    result = content_affinity(user, game, affinity_anchors)
    points, labels = shift(user.get('learning'), game)
    if not points:
        return result
    base = result['affinity']
    return {**result, 'affinity': max(0, min(100, base + points)),
            'reasons': [*result['reasons'], explain(points, labels)],
            'learning': {'base': base, 'shift': points, 'facets': labels}}
