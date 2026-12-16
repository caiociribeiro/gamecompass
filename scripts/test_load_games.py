"""Estúdios e peças que vão para o grafo, sem Neo4j. A gravação é testada em test_game_loader.py --integration."""
import json
import unittest

from game_catalog import ROOT
from load_games import GRAPH_VERSION, prepare_payload, split_studios

DATA = json.loads((ROOT / "data/catalog/games_manual_v1.json").read_text(encoding="utf-8-sig"))


class StudioTests(unittest.TestCase):
    def names(self, text):
        return [(studio["name"], studio["lead"]) for studio in split_studios(text)]

    def test_company_suffix_is_part_of_the_name(self):
        self.assertEqual(self.names("FromSoftware, Inc."), [("FromSoftware, Inc.", True)])
        self.assertEqual(self.names("Maddy Makes Games Inc., Extremely OK Games, Ltd."),
                         [("Maddy Makes Games Inc.", True), ("Extremely OK Games, Ltd.", False)])

    def test_ports_lose_the_system_note_and_do_not_repeat(self):
        self.assertEqual(self.names("Firaxis Games, Aspyr (Mac), Aspyr (Linux)"), [("Firaxis Games", True), ("Aspyr", False)])

    def test_nothing_informed_means_no_studio(self):
        self.assertEqual((split_studios(None), split_studios(" , ")), ([], []))


class CatalogGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {row["id"]: row for row in prepare_payload(DATA)}

    def test_every_game_has_one_lead_studio(self):
        for row in self.rows.values():
            self.assertEqual(sum(studio["lead"] for studio in row["studios"]), 1, row["properties"]["title"])
            self.assertEqual(row["properties"]["graph_version"], GRAPH_VERSION)

    def test_one_name_per_studio(self):
        names = {}
        for row in self.rows.values():
            for studio in row["studios"]:
                self.assertEqual(names.setdefault(studio["id"], studio["name"]), studio["name"])
        self.assertEqual(names["creative assembly"], "Creative Assembly")

    def test_requirements_cite_only_known_parts(self):
        known = {(part["component_type"], part["name"]) for part in DATA["hardware"]}
        parts = [item for row in self.rows.values() for item in row["requires"]]
        self.assertTrue(parts)
        self.assertLessEqual({(item["kind"], item["part"]) for item in parts}, known)

    def test_cyberpunk_minimum_matches_the_steam_text(self):
        parts = {(item["kind"], item["part"]) for item in self.rows["1091500"]["requires"]
                 if (item["platform"], item["level"]) == ("Windows", "minimum")}
        self.assertEqual(parts, {("CPU", "Intel Core i7-6700"), ("CPU", "AMD Ryzen 5 1600"), ("GPU", "NVIDIA GeForce GTX 1060 6GB"),
                                 ("GPU", "AMD Radeon RX 580 8GB"), ("GPU", "Intel Arc A380 6GB")})


if __name__ == "__main__":
    unittest.main()
