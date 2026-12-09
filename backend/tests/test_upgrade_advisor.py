"""Melhor troca de uma peça. Peças, notas e jogos abaixo são fixtures, não benchmarks reais."""

import unittest

from app.services.recommendation_engine import describe_match
from app.services.upgrade_advisor import upgrade_options

VERSION = "manual_v1"


def part(name, vendor, score):
    return {"id": name, "name": name, "vendor": vendor, "performance_score": score, "score_version": VERSION}


HARDWARE = {
    "CPU": [part("CPU fixture A100", "Intel", 100), part("CPU fixture B200", "AMD", 200), part("CPU fixture C300", "Intel", 300)],
    "GPU": [part("GPU fixture G100", "NVIDIA", 100), part("GPU fixture G150", "AMD", 150),
            part("GPU fixture G200", "NVIDIA", 200), part("GPU fixture G400", "AMD", 400)],
    "score_version": VERSION,
}


def block(cpu, gpu, ram, os_text="Windows 10 64-bit"):
    return {"text": "Requisito fixture", "os_text": os_text, "score_version": VERSION, "status": "resolved", "issues": [],
            "requirements": {"cpu_score": cpu, "gpu_score": gpu, "ram_gb": ram}}


def game(appid, minimum, recommended=None, native=True):
    return {"id": appid, "title": f"Jogo fixture {appid}", "genres": ["RPG"], "themes": ["Fantasia"], "themes_status": "classified", "developer": "Fixture",
            "platforms": {"Windows": {"native_support": native, "minimum": minimum, "recommended": recommended},
                          "Linux": {"native_support": False, "minimum": None, "recommended": None},
                          "macOS": {"native_support": False, "minimum": None, "recommended": None}}}


PROFILE = {"cpuId": "CPU fixture A100", "gpuId": "GPU fixture G100", "ramGb": 8, "os": "Windows", "windowsVersion": "11"}
USER = {"genres": ["RPG"], "themes": ["Fantasia"], "anchorIds": [], "hardware": PROFILE}


def excluded(*games):
    """Como em build_recommendations: o resultado do motor para cada jogo que não roda."""
    return [describe_match(USER, item, [], HARDWARE) for item in games]


class UpgradeAdvisorTests(unittest.TestCase):
    def test_gpu_upgrade_counts_games_that_only_fail_on_the_gpu_with_lowest_sufficient_model(self):
        games = [game("1", block(100, 150, 8)), game("2", block(100, 200, 8)), game("3", block(100, 400, 8))]
        options = upgrade_options(USER, excluded(*games), HARDWARE)
        self.assertEqual([item["kind"] for item in options], ["GPU"])
        gpu = options[0]
        self.assertEqual(gpu["count"], 3)
        first, last = gpu["steps"]
        self.assertEqual((first["level"], first["count"]), (150, 1))
        self.assertEqual(first["models"][0]["name"], "GPU fixture G150")
        self.assertEqual((last["level"], last["count"]), (400, 3))
        self.assertEqual([item["id"] for item in last["games"]], ["1", "2", "3"])

    def test_game_failing_on_two_parts_is_not_unlocked_by_a_single_swap(self):
        games = [game("1", block(200, 200, 8)), game("2", block(100, 200, 8))]
        options = {item["kind"]: item for item in upgrade_options(USER, excluded(*games), HARDWARE)}
        self.assertEqual(options["GPU"]["count"], 1)
        self.assertNotIn("CPU", options)

    def test_ram_and_cpu_options_are_ranked_by_how_many_games_they_unlock(self):
        games = [game("1", block(200, 100, 8)), game("2", block(100, 100, 16)), game("3", block(100, 100, 12))]
        options = upgrade_options(USER, excluded(*games), HARDWARE)
        self.assertEqual([(item["kind"], item["count"]) for item in options], [("RAM", 2), ("CPU", 1)])
        self.assertEqual([step["models"][0]["name"] for step in options[0]["steps"]],
                         ["12 GB de RAM no total", "16 GB de RAM no total"])

    def test_games_without_native_support_or_with_pending_requirements_are_never_counted(self):
        games = [game("1", block(100, 200, 8), native=False), game("2", block(None, 200, 8))]
        self.assertEqual(upgrade_options(USER, excluded(*games), HARDWARE), [])

    def test_result_agrees_with_the_frozen_engine(self):
        games = [game("1", block(100, 150, 8)), game("2", block(300, 100, 8)), game("3", block(100, 100, 32))]
        for option in upgrade_options(USER, excluded(*games), HARDWARE):
            for step in option["steps"]:
                field = {"CPU": "cpuId", "GPU": "gpuId"}.get(option["kind"])
                swapped = {**PROFILE, field: step["models"][0]["partId"]} if field else {**PROFILE, "ramGb": step["level"]}
                for unlocked in step["games"]:
                    item = next(g for g in games if g["id"] == unlocked["id"])
                    self.assertTrue(describe_match({**USER, "hardware": swapped}, item, [], HARDWARE)["compatible"])

    def test_no_profile_or_nothing_excluded_means_no_options(self):
        self.assertEqual(upgrade_options({**USER, "hardware": None}, excluded(game("1", block(100, 200, 8))), HARDWARE), [])
        self.assertEqual(upgrade_options(USER, [], HARDWARE), [])


if __name__ == "__main__":
    unittest.main()
