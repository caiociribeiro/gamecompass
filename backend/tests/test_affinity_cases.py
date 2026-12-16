"""Casos de ouro da afinidade com reações (data/evaluation/affinity_cases.json), escritos antes do aprendizado.

"before" é o cálculo sem nenhuma reação; "after" é a rules_v2 (curtidas como âncoras extras + ajuste aprendido);
"shift" é só o ajuste aprendido, medido contra o rules_v1 com as mesmas âncoras extras.
"""

import json
import unittest

from app.services.affinity import content_affinity, title_key
from app.services.hardware import ROOT
from app.services.reaction_learning import ENGINE_VERSION, MAX_SHIFT, learn, learned_affinity, shift
from app.services.recommendation_engine import ENGINE_VERSION as RULES_V1, MIN_AFFINITY

CASES = json.loads((ROOT / 'data/evaluation/affinity_cases.json').read_text(encoding='utf-8'))


def game(gid):
    entry = CASES['games'][gid]
    return {'id': gid, 'title': gid, 'genres': entry['genres'], 'themes': entry['themes'],
            'themes_status': 'classified', 'developer': ''}


def evaluate(case):
    anchors = [game(gid) for gid in CASES['anchors']]
    user = {**case['profile'], 'anchorIds': CASES['anchors']}
    liked, disliked = [game(gid) for gid in case['liked']], [game(gid) for gid in case['disliked']]
    learning = learn(liked, disliked)
    learned_user = {**user, **({'learning': learning} if learning else {})}
    candidates = [gid for gid in CASES['games'] if gid not in CASES['anchors']]
    before, v1, after = {}, {}, {}
    for gid in candidates:
        extras = [g for g in liked if g['id'] != gid]
        before[gid] = content_affinity(user, game(gid), anchors)
        v1[gid] = content_affinity(user, game(gid), anchors + extras)
        after[gid] = learned_affinity(learned_user, game(gid), anchors + extras)
    return learning, before, v1, after


def ahead(results, first, second):
    rank = lambda gid: (-results[gid]['affinity'], title_key(gid), gid)
    return rank(first) < rank(second)


class AffinityGoldCases(unittest.TestCase):
    def test_every_case(self):
        for case in CASES['cases']:
            with self.subTest(case=case['id']):
                learning, before, v1, after = evaluate(case)
                expect = case['expect']
                self.assertEqual(ENGINE_VERSION if learning else RULES_V1, expect['engine'])
                for first, second in expect.get('before', []):
                    self.assertTrue(ahead(before, first, second), f'antes: {first} deveria vir antes de {second}')
                for first, second in expect.get('after', []):
                    self.assertTrue(ahead(after, first, second),
                                    f"depois: {first} ({after[first]['affinity']}) antes de {second} ({after[second]['affinity']})")
                for gid, (low, high) in expect.get('shift', {}).items():
                    moved = after[gid]['affinity'] - v1[gid]['affinity']
                    self.assertTrue(low <= moved <= high, f'{gid} mudou {moved}, esperado entre {low} e {high}')
                for gid in expect.get('below_cut_after', []):
                    self.assertLess(after[gid]['affinity'], MIN_AFFINITY, gid)
                for gid, word in expect.get('reason_mentions', {}).items():
                    self.assertTrue(any(word in reason for reason in after[gid]['reasons']), after[gid]['reasons'])

    def test_no_game_moves_more_than_the_cap_in_any_case(self):
        for case in CASES['cases']:
            _, _, v1, after = evaluate(case)
            for gid in after:
                self.assertLessEqual(abs(after[gid]['affinity'] - v1[gid]['affinity']), MAX_SHIFT, (case['id'], gid))

    def test_without_learning_the_result_is_exactly_rules_v1(self):
        case = next(c for c in CASES['cases'] if c['id'] == 'sem_reacoes')
        _, before, v1, after = evaluate(case)
        self.assertEqual(after, v1)
        self.assertEqual(v1, before)


class RealCatalogLearning(unittest.TestCase):
    """Com o catálogo real: três curtidas de terror sobem jogos de terror, não o catálogo inteiro.

    Sem descontar a frequência das facetas no catálogo, Ação e Aventura (as mais comuns) levavam jogos como
    Terraria e Valheim ao teto de +15; este teste trava a correção.
    """

    @classmethod
    def setUpClass(cls):
        catalog = json.loads((ROOT / 'data/catalog/games_manual_v1.json').read_text(encoding='utf-8-sig'))['games']
        cls.games = {game['id']: {**game, 'themes_status': 'classified'} for game in catalog}
        liked = [cls.games[gid] for gid in ('2050650', '424840', '550')]  # Resident Evil 4, Little Nightmares, Left 4 Dead 2
        cls.learning = learn(liked, [])
        cls.shifts = {gid: shift(cls.learning, game)[0] for gid, game in cls.games.items()}

    def test_the_biggest_moves_are_horror_games(self):
        top = sorted(self.shifts, key=lambda gid: -self.shifts[gid])[:5]
        self.assertTrue(all('Terror' in self.games[gid]['themes'] for gid in top), [self.games[g]['title'] for g in top])

    def test_common_facets_alone_do_not_move_a_game_much(self):
        for gid, game in self.games.items():
            if 'Terror' not in game['themes']:
                self.assertLessEqual(self.shifts[gid], 10, game['title'])
        action = self.learning['facets'].get('acao', {'score': 0})['score']
        self.assertLess(abs(action) * MAX_SHIFT, 0.5,
                        'Ação está na maior parte do catálogo: curtir jogos de ação quase não diz nada')


if __name__ == '__main__':
    unittest.main()
