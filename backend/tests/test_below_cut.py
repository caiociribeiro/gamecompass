"""Jogos abaixo do corte e decomposição da afinidade (fora do rules_v1)."""

import json
from pathlib import Path
import unittest

from app.services.affinity import content_affinity
from app.services.below_cut import affinity_breakdown, below_cut
from test_upgrade_advisor import HARDWARE, PROFILE

PARITY = json.loads((Path(__file__).parent / "fixtures/engine_parity.json").read_text(encoding="utf-8"))


def game(appid, genres, themes, developer="Fixture"):
    """Jogo fixture: só o que a afinidade lê."""
    return {"id": appid, "title": f"Jogo fixture {appid}", "genres": genres, "themes": themes,
            "themes_status": "classified", "developer": developer, "image_url": None, "year": 2020, "price_text": None,
            "platforms": {"Windows": {"native_support": True, "minimum": None, "recommended": None}}}


ANCHORS = [game("1", ["RPG", "Ação"], ["Fantasia"]), game("2", ["RPG"], ["Fantasia", "Narrativa"]),
           game("3", ["Ação"], ["Mundo aberto"])]
USER = {"genres": ["RPG"], "themes": ["Fantasia"], "anchorIds": ["1", "2", "3"], "hardware": PROFILE}


class BreakdownTests(unittest.TestCase):
    def test_points_add_up_to_the_engine_affinity_in_every_parity_case(self):
        cases = [case for case in PARITY if case["function"] == "contentAffinity"]
        self.assertGreater(len(cases), 0)
        for case in cases:
            user, item, anchors = case["args"]
            parts = affinity_breakdown(user, item, anchors)
            engine = content_affinity(user, item, anchors)["affinity"]
            # O motor divide uma vez só e arredonda o total; somar as partes já divididas pode cair do outro lado do meio ponto.
            self.assertLessEqual(abs(sum(part["points"] for part in parts) - engine), 0.5 + 1e-9, item["id"])

    def test_breakdown_names_what_is_missing(self):
        parts = {part["id"]: part for part in affinity_breakdown(USER, game("9", ["Puzzle"], ["Relaxante"], "Outro"), ANCHORS)}
        self.assertEqual(parts["genres"]["detail"], "nenhum dos seus gêneros (RPG)")
        self.assertEqual(parts["themes"]["detail"], "nenhuma das suas temáticas (Fantasia)")
        self.assertEqual(parts["studio"]["detail"], "nenhuma âncora do mesmo estúdio")
        self.assertEqual((parts["genres"]["weight"], parts["genres"]["points"]), (40, 0))


class BelowCutTests(unittest.TestCase):
    def test_lists_only_games_under_the_cut_closest_first_without_anchors_or_dislikes(self):
        games = ANCHORS + [game("10", ["RPG"], ["Fantasia"]), game("11", ["Puzzle"], ["Relaxante"], "Outro"),
                           game("12", ["Ação"], ["Relaxante"], "Outro"), game("13", ["Puzzle"], ["Fantasia"], "Outro")]
        result = below_cut({**USER, "dislikedIds": ["13"]}, games, HARDWARE)
        ids = [item["game"]["id"] for item in result["items"]]
        self.assertNotIn("10", ids)  # combina: fica nas sugestões
        self.assertNotIn("13", ids)  # não curtido
        self.assertFalse(set(ids) & {"1", "2", "3"})
        self.assertEqual(ids, ["12", "11"])
        affinities = [item["affinity"] for item in result["items"]]
        self.assertTrue(all(value < result["minimum_affinity"] for value in affinities))
        self.assertEqual(result["items"][0]["missing"], result["minimum_affinity"] - affinities[0])
        self.assertEqual(result["total"], 2)
        self.assertNotIn("platforms", result["items"][0]["game"])

    def test_incomplete_profile_has_no_cut(self):
        self.assertEqual(below_cut({**USER, "genres": []}, ANCHORS + [game("11", ["Puzzle"], [])], HARDWARE)["items"], [])

    def test_limit(self):
        games = ANCHORS + [game(str(100 + n), ["Puzzle"], ["Relaxante"], "Outro") for n in range(5)]
        result = below_cut(USER, games, HARDWARE, limit=2)
        self.assertEqual((len(result["items"]), result["total"]), (2, 5))


if __name__ == "__main__":
    unittest.main()
