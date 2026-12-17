"""Testes HTTP com Steam e driver substituídos por fixtures identificadas."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from threading import Lock
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from neo4j.exceptions import ServiceUnavailable

from app.main import app
from app.services.hardware import ROOT, matching_context, read_hardware
from app.services.steam import SteamClient, SteamError, Snapshot, normalize_game


def fixture_data(appid="1091500"):
    """Dados fictícios de teste; os números não são benchmarks reais."""
    return {
        "type": "game", "steam_appid": int(appid), "name": f"Jogo fixture {appid}",
        "developers": ["Estúdio fixture"], "short_description": "<b>Descrição fixture</b><script>oculto</script>",
        "release_date": {"date": "10 out. 2026"}, "is_free": False,
        "price_overview": {"final_formatted": "R$ 10,00", "currency": "BRL"},
        "header_image": "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/1091500/header.jpg",
        "genres": [{"id": "3", "description": "RPG"}],
        "categories": [{"id": 2, "description": "Um jogador"}],
        "platforms": {"windows": True, "mac": True, "linux": False},
        "pc_requirements": {
            "minimum": "<strong>Mínimos:</strong><br>SO: Windows 10<br>Processador: AMD Ryzen 5 3600<br>Memória: 8192 MB de RAM<br>Placa de vídeo: NVIDIA GeForce RTX 5070 12GB",
            "recommended": "<strong>Recomendados:</strong><br>SO: Windows 11<br>Processador: AMD Ryzen 7 9800X3D<br>Memória: 16 GB RAM<br>Placa de vídeo: AMD Radeon RX 7900 GRE 16GB",
        },
        "mac_requirements": {"minimum": "OS: macOS 15.5<br>Processor: M1<br>Memory: 16 GB RAM"},
        "linux_requirements": [],
    }


def fixture_rows():
    return [{"component_type": kind, "name": name, "performance_score": score, "score_version": "manual_v1"}
        for kind, name, score in [
            ("CPU", "AMD Ryzen 5 3600", 777),
            ("CPU", "AMD Ryzen 7 9800X3D", 888),
            ("GPU", "NVIDIA GeForce RTX 5070 12GB", 555),
            ("GPU", "AMD Radeon RX 7900 GRE 16GB", None),
        ]]


class FakeResult:
    def __init__(self, rows): self.rows = rows
    def data(self): return deepcopy(self.rows)
    def single(self): return {"status": 1}


class FakeDriver:
    def __init__(self):
        self.rows = fixture_rows()
        self.queries = []
        self.error = None
        self.graph_rows = []
        self.title_rows = []
        self.similar_rows = []
    def session(self, **kwargs):
        self.session_options = kwargs
        return self
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute_read(self, function):
        if self.error: raise self.error
        return function(self)
    def run(self, query, **params):
        if self.error: raise self.error
        self.queries.append((query, params))
        if "shared_genres" in query:
            return FakeResult(self.similar_rows)
        if "c.catalog_json" in query:
            return FakeResult(self.graph_rows)
        return FakeResult(self.title_rows if "AS title" in query else self.rows)
    def close(self): pass


class CatalogTests(unittest.TestCase):
    def test_notes_only_recommended_stays_visible_without_scores_in_steam_and_old_graph_data(self):
        data = fixture_data("418530")
        data["pc_requirements"]["recommended"] = (
            "Recommended:<br>Requires a 64-bit processor and operating system"
            "<br>Network: Broadband Internet connection<br>Additional Notes: Gamepad Recommended")
        self.responses["418530"] = (200, {"418530": {"success": True, "data": data}})
        response = self.client.get("/api/games/418530")
        self.assertEqual(response.status_code, 200)
        game = response.json()
        block = game["platforms"]["Windows"]["recommended"]
        self.assertEqual(block["requirements_kind"], "notes_only")
        self.assertIn("Gamepad Recommended", block["text"])
        self.assertTrue(all(value is None for value in block["requirements"].values()))
        del block["requirements_kind"]
        self.driver.graph_rows = [{"id": "418530", "catalog_json": json.dumps(game),
                                   "genres": ["Plataforma"], "tags": ["Exploração"], "shared": []}]
        refreshed = self.client.get("/api/games/418530").json()
        self.assertEqual(refreshed["catalog_source"], "neo4j")
        self.assertEqual(refreshed["platforms"]["Windows"]["recommended"]["requirements_kind"], "notes_only")
        self.assertIsNone(refreshed["rec_gpu_score"])
        self.assertEqual(refreshed["min_gpu_score"], 555)

    def test_l4d2_recommended_generic_gpu_uses_current_database_reference_score(self):
        data = fixture_data("550")
        data["pc_requirements"]["recommended"] = (
            "OS: Windows 7<br>Processor: Intel core 2 duo 2.4GHz<br>Memory: 2 GB RAM"
            "<br>Graphics: Video Card Shader model 3.0. NVidia 7600, ATI X1600 or better")
        self.driver.rows.extend({"component_type": kind, "name": name, "performance_score": score,
                                 "score_version": "manual_v1"} for kind, name, score in [
            ("CPU", "Intel Core 2 Duo E6600", 5), ("GPU", "NVIDIA GeForce 7600 256MB", 987)])
        self.responses["550"] = (200, {"550": {"success": True, "data": data}})
        response = self.client.get("/api/games/550")
        self.assertEqual(response.status_code, 200)
        block = response.json()["platforms"]["Windows"]["recommended"]
        self.assertEqual(block["status"], "resolved")
        self.assertEqual(block["requirements"]["gpu_score"], 987)
        self.assertEqual(block["hardware"]["GPU"]["method"], "manual_reference")

    def test_little_nightmares_gpu_spelling_uses_current_database_in_steam_and_graph(self):
        data = fixture_data("424840")
        data["pc_requirements"] = {level: (
            f"OS: Windows 7, 64-bit<br>Processor: {cpu}<br>Memory: {ram} GB RAM<br>Graphics: {gpu}")
            for level, cpu, ram, gpu in [
                ("minimum", "Intel CPU Core i3", 4, "Nvidia GTX 460"),
                ("recommended", "Intel CPU Core i7", 8, "Nvidia GPU GeForce GTX 660")]}
        self.driver.rows.extend({"component_type": kind, "name": name, "performance_score": score,
                                 "score_version": "manual_v1"} for kind, name, score in [
            ("CPU", "Intel Core i3-4130", 30), ("CPU", "Intel Core i7-3770", 60),
            ("GPU", "NVIDIA GeForce GTX 460", 8), ("GPU", "NVIDIA GeForce GTX 660", 987)])
        self.responses["424840"] = (200, {"424840": {"success": True, "data": data}})
        response = self.client.get("/api/games/424840")
        self.assertEqual(response.status_code, 200)
        game = response.json()
        self.assertEqual(game["platforms"]["Windows"]["recommended"]["requirements"]["gpu_score"], 987)
        self.driver.graph_rows = [{"id": "424840", "catalog_json": json.dumps(game),
                                   "genres": ["Plataforma"], "tags": ["Terror"], "shared": []}]
        gpu = next(row for row in self.driver.rows if row["name"] == "NVIDIA GeForce GTX 660")
        for score in (654, None):
            gpu["performance_score"] = score
            response = self.client.get("/api/games/424840")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["catalog_source"], "neo4j")
            block = response.json()["platforms"]["Windows"]["recommended"]
            self.assertEqual(block["requirements"]["gpu_score"], score)
            if score is None:
                self.assertEqual(block["status"], "needs_review")

    def test_live_steam_legacy_levels_are_split_without_inheriting_recommended(self):
        data = fixture_data("400")
        data["pc_requirements"] = {"minimum": (
            "<b>Mínimo:</b> Processador a 1.7 GHz, 512MB de RAM, placa gráfica DirectX 8.1, Windows 7/Vista/XP"
            "<br><b>Recomendado:</b> Processador Pentium 4, 2GB de RAM, placa gráfica DirectX 9, Windows 10")}
        self.responses["400"] = (200, {"400": {"success": True, "data": data}})
        response = self.client.get("/api/games/400")
        self.assertEqual(response.status_code, 200)
        platform = response.json()["platforms"]["Windows"]
        self.assertEqual(platform["minimum"]["requirements"]["ram_gb"], 1)
        self.assertEqual(platform["recommended"]["requirements"]["ram_gb"], 2)
        self.assertEqual(platform["recommended"]["os_text"], "Windows 10")
        self.assertNotIn("Recomendado:", platform["minimum"]["text"])
        self.assertIsNone(platform["minimum"]["requirements"]["gpu_score"])

    def graph_fixture(self, appid="1091500"):
        game = normalize_game(Snapshot(fixture_data(appid), {"source_url": "https://example.org/fixture"}), matching_context(read_hardware(self.driver, "neo4j")))
        self.driver.graph_rows = [{"id": appid, "catalog_json": json.dumps(game),
            "genres": ["RPG"], "tags": ["Fantasia"], "shared": ["RPG"]}]

    def test_graph_game_uses_edges_and_current_database_scores_without_steam(self):
        self.graph_fixture()
        self.driver.rows[0]["performance_score"] = 901
        data = self.client.get("/api/games/1091500").json()
        self.assertEqual(data["catalog_source"], "neo4j")
        self.assertEqual(data["themes"], ["Fantasia"])
        self.assertEqual(data["themes_status"], "classified")
        self.assertEqual(data["platforms"]["Windows"]["minimum"]["requirements"]["cpu_score"], 901)
        self.assertEqual(data["min_cpu_score"], 901)
        self.assertEqual(self.calls, [])

    def test_graph_collection_reports_correct_source(self):
        self.graph_fixture()
        data = self.client.get("/api/games?appids=1091500").json()
        self.assertEqual(data["source"], "neo4j")
        self.assertEqual(self.calls, [])

    def test_graph_candidates_receive_anchor_and_profile_filters(self):
        self.graph_fixture("620")
        response = self.client.get("/api/games/discover", params={"anchor_ids": "1091500,292030", "genres": "RPG,Aventura", "tags": "Fantasia"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["source"], "neo4j")
        self.assertEqual(data["items"][0]["id"], "620")
        params = next(params for query, params in self.driver.queries if "c.catalog_json" in query)
        self.assertEqual(params["anchors"], ["1091500", "292030"])
        self.assertEqual(params["excluded"], params["anchors"])
        self.assertEqual(params["genres"], ["RPG", "Aventura"])
        self.assertEqual(params["tags"], ["Fantasia"])
        self.assertEqual(self.calls, [])

    def test_empty_graph_discovery_explains_steam_fallback(self):
        data = self.client.get("/api/games/discover").json()
        self.assertEqual(data["source"], "steam")
        self.assertTrue(any("catalogados" in issue["message"] for issue in data["issues"]))

    def similar_fixture(self):
        """Fixture: o jogo 10 tem 4 facetas (RPG, Ação, Fantasia, Exploração); os candidatos variam o que compartilham."""
        self.driver.similar_rows = [
            {"id": "11", "title": "Jogo fixture 11", "shared_genres": ["RPG"], "shared_tags": ["Fantasia"], "mine": 4, "theirs": 2, "same_studio": False},
            {"id": "12", "title": "Jogo fixture 12", "shared_genres": ["RPG", "Ação"], "shared_tags": [], "mine": 4, "theirs": 6, "same_studio": True},
            {"id": "13", "title": "Jogo fixture 13", "shared_genres": ["Ação"], "shared_tags": [], "mine": 4, "theirs": 4, "same_studio": True},
        ]
        rows = []
        for appid, developer in (("11", "Outro estúdio"), ("12", "Estúdio fixture"), ("13", "Estúdio fixture")):
            game = normalize_game(Snapshot(fixture_data(appid), {"source_url": "https://example.org/fixture"}), None)
            game["developer"] = developer
            rows.append({"id": appid, "catalog_json": json.dumps(game), "genres": [], "tags": [], "shared": []})
        target = normalize_game(Snapshot(fixture_data("10"), {"source_url": "https://example.org/fixture"}), None)
        rows.append({"id": "10", "catalog_json": json.dumps(target), "genres": [], "tags": [], "shared": []})
        self.driver.graph_rows = rows

    def test_similar_games_rank_by_shared_genres_and_themes_then_studio(self):
        self.similar_fixture()
        response = self.client.get("/api/games/10/similar")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["source"], "neo4j")
        # 11: 2/(4+2-2)=0,50; 12: 2/(4+6-2)=0,25 + estúdio; 13: 1/(4+4-1)=0,14 + estúdio.
        self.assertEqual([item["id"] for item in data["items"]], ["11", "12", "13"])
        first, second = data["items"][0], data["items"][1]
        self.assertEqual((first["shared_genres"], first["shared_themes"], first["same_developer"]), (["RPG"], ["Fantasia"], False))
        self.assertTrue(second["same_developer"])
        self.assertTrue(first["image_url"].startswith("https://"))
        self.assertNotIn("platforms", first)
        params = next(params for query, params in self.driver.queries if "shared_genres" in query)
        self.assertEqual((params["id"], params["hidden"]), ("10", []))
        self.assertEqual(self.calls, [])

    def test_similar_games_studio_breaks_close_ties(self):
        self.similar_fixture()
        self.driver.similar_rows[1]["theirs"] = 4  # 12: 2/(4+4-2)=0,33 + 0,10 do estúdio = 0,43.
        self.driver.similar_rows[0]["theirs"] = 6  # 11: 2/(4+6-2)=0,25, sem estúdio; 13 fica em 0,14 + 0,10.
        ids = [item["id"] for item in self.client.get("/api/games/10/similar").json()["items"]]
        self.assertEqual(ids, ["12", "11", "13"])

    def test_similar_games_outside_the_catalog_are_empty_not_invented(self):
        response = self.client.get("/api/games/10/similar")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(self.calls, [])

    def test_similar_games_need_the_database(self):
        self.driver.error = ServiceUnavailable("fixture")
        self.assertEqual(self.client.get("/api/games/10/similar").status_code, 503)

    def test_similar_games_reject_invalid_appid(self):
        self.assertEqual(self.client.get("/api/games/abc/similar").status_code, 422)

    def test_graph_discovery_rejects_invalid_filters(self):
        for params in ({"anchor_ids": "1,2,3,4"}, {"tags": "Fantasia,,Terror"}, {"genres": "a" * 81}):
            self.assertEqual(self.client.get("/api/games/discover", params=params).status_code, 422)
        self.assertEqual(self.calls, [])

    def setUp(self):
        self.driver = FakeDriver()
        self.calls = []
        self.responses = {}
        self.search_rows = [{"id": 1091500, "name": "Jogo fixture 1091500", "type": "app"}]
        def handle(request):
            self.calls.append(request)
            if request.url.path.endswith("/storesearch/"):
                if "search" in self.responses:
                    status, body = self.responses["search"]
                    return httpx.Response(status, json=body)
                return httpx.Response(200, json={"total": len(self.search_rows), "items": self.search_rows})
            if request.url.path.endswith("/featuredcategories/"):
                return httpx.Response(200, json={"top_sellers": {"items": [
                    {"id": 10, "type": 0}, {"id": 11, "type": 0},
                    {"id": 10, "type": 0}, {"id": 99, "type": 1}]}})
            appid = request.url.params["appids"]
            if appid in self.responses:
                status, body = self.responses[appid]
                return httpx.Response(status, json=body)
            return httpx.Response(200, json={appid: {"success": True, "data": fixture_data(appid)}})
        self.steam = SteamClient(httpx.Client(transport=httpx.MockTransport(handle)), min_interval=0)
        self.driver_patch = patch("app.main.GraphDatabase.driver", return_value=self.driver)
        self.steam_patch = patch("app.main.SteamClient", return_value=self.steam)
        self.driver_patch.start()
        self.steam_patch.start()
        self.client = TestClient(app).__enter__()
        self.addCleanup(self.driver_patch.stop)
        self.addCleanup(self.steam_patch.stop)
        self.addCleanup(lambda: self.client.__exit__(None, None, None))

    def test_hardware_is_read_only_and_uses_database_scores(self):
        response = self.client.get("/api/hardware")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["CPU"][0]["performance_score"], 777)
        self.assertIsNone(data["GPU"][1]["performance_score"])
        self.assertEqual(data["CPU"][0]["id"], "AMD Ryzen 5 3600")
        self.assertEqual(self.driver.session_options["default_access_mode"], "READ")
        for query, params in self.driver.queries:
            self.assertNotRegex(query, r"\b(?:MERGE|CREATE|SET|DELETE|REMOVE)\b")
            self.assertIn("score_version = $version", query)
            self.assertEqual(params, {"version": "manual_v1"})

    def test_empty_database_never_falls_back_to_csv_or_mock_parts(self):
        self.driver.rows = []
        data = self.client.get("/api/hardware").json()
        self.assertEqual((data["CPU"], data["GPU"]), ([], []))

    def test_unavailable_database_returns_503_for_hardware(self):
        self.driver.error = ServiceUnavailable("fixture")
        self.assertEqual(self.client.get("/api/hardware").status_code, 503)

    def test_legacy_version_is_not_exposed_as_manual(self):
        self.driver.rows[0]["score_version"] = "passmark"
        self.assertEqual(self.client.get("/api/hardware").status_code, 503)

    def test_game_maps_minimum_recommended_and_platforms_separately(self):
        response = self.client.get("/api/games/1091500")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id"], "1091500")
        self.assertEqual(data["genres"], ["RPG"])
        self.assertEqual(data["themes"], [])
        self.assertEqual(data["themes_status"], "pending")
        self.assertNotIn("features", data)
        self.assertNotIn("oculto", data["summary"])
        self.assertEqual(data["platforms"]["Windows"]["minimum"]["requirements"], {"ram_gb": 8, "cpu_score": 777, "gpu_score": 555})
        self.assertEqual(data["platforms"]["Windows"]["recommended"]["requirements"], {"ram_gb": 16, "cpu_score": 888, "gpu_score": None})
        self.assertEqual(data["platforms"]["macOS"]["minimum"]["requirements"]["ram_gb"], 16)
        self.assertFalse(data["platforms"]["Linux"]["native_support"])
        self.assertIsNone(data["platforms"]["Linux"]["minimum"])
        self.assertEqual(len(data["source"]["response_sha256"]), 64)
        self.assertEqual(len(data["hardware_source"]["hardware_sha256"]), 64)
        self.assertEqual(self.calls[0].url.params["l"], "brazilian")

    def test_steam_returns_portuguese_os_and_fractional_ram(self):
        data = fixture_data()
        data["pc_requirements"]["minimum"] = (
            data["pc_requirements"]["minimum"]
            .replace("SO: Windows 10", "Sistema Operativo *: Windows 11")
            .replace("8192 MB de RAM", "2.5 GB RAM")
        )
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        response = self.client.get("/api/games/1091500")
        self.assertEqual(response.status_code, 200)
        block = response.json()["platforms"]["Windows"]["minimum"]
        self.assertEqual(block["os_text"], "Windows 11")
        self.assertEqual(block["requirements"]["ram_gb"], 3)

    def test_graph_refresh_preserves_the_portuguese_os_label(self):
        self.graph_fixture()
        game = json.loads(self.driver.graph_rows[0]["catalog_json"])
        game["platforms"]["Windows"]["minimum"]["text"] = (
            game["platforms"]["Windows"]["minimum"]["text"]
            .replace("SO: Windows 10", "Sistema Operativo: Windows 10 - 64-bit")
        )
        self.driver.graph_rows[0]["catalog_json"] = json.dumps(game)
        response = self.client.get("/api/games/1091500")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["platforms"]["Windows"]["minimum"]["os_text"], "Windows 10 - 64-bit")
        self.assertEqual(self.calls, [])

    def test_steam_cache_reprocesses_current_database_scores(self):
        first = self.client.get("/api/games/1091500").json()
        self.driver.rows[0]["performance_score"] = 123
        second = self.client.get("/api/games/1091500").json()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(second["platforms"]["Windows"]["minimum"]["requirements"]["cpu_score"], 123)
        self.assertNotEqual(first["hardware_source"]["hardware_sha256"], second["hardware_source"]["hardware_sha256"])

    def test_games_remain_visible_with_database_unavailable(self):
        self.driver.error = ServiceUnavailable("fixture")
        data = self.client.get("/api/games/1091500").json()
        self.assertEqual(data["title"], "Jogo fixture 1091500")
        self.assertIsNone(data["hardware_source"])
        self.assertIsNone(data["platforms"]["Windows"]["minimum"]["requirements"]["cpu_score"])

    def test_invalid_appid_is_rejected_before_http(self):
        for appid in ("abc", "0", "001", "123456789012345"):
            self.assertEqual(self.client.get("/api/games/" + appid).status_code, 422)
        self.assertEqual(len(self.calls), 0)

    def test_steam_unavailable_app_is_404(self):
        self.responses["1091500"] = (200, {"1091500": {"success": False}})
        self.assertEqual(self.client.get("/api/games/1091500").status_code, 404)

    def test_rate_limit_is_visible_and_not_cached_as_a_game(self):
        self.responses["1091500"] = (429, {})
        self.assertEqual(self.client.get("/api/games/1091500").status_code, 503)
        del self.responses["1091500"]
        self.assertEqual(self.client.get("/api/games/1091500").status_code, 200)

    def test_wrong_identity_and_non_game_are_rejected(self):
        data = fixture_data("999")
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        self.assertEqual(self.client.get("/api/games/1091500").status_code, 502)
        data = fixture_data()
        data["type"] = "dlc"
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        self.assertEqual(self.client.get("/api/games/1091500").status_code, 404)

    def test_partial_selection_reports_failed_appids(self):
        self.responses["1091500"] = (200, {"1091500": {"success": False}})
        response = self.client.get("/api/games?appids=1091500,620")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["issues"][0]["appid"], "1091500")

    def test_saved_anchor_is_reloaded_without_a_preset_catalog(self):
        response = self.client.get("/api/games?appids=12345")
        self.assertEqual(response.status_code, 200)
        self.assertIn("12345", [game["id"] for game in response.json()["items"]])
        self.assertEqual(len(response.json()["items"]), 1)
        self.assertEqual(self.client.get("/api/games?appids=" + ",".join(str(i) for i in range(1, 32))).status_code, 422)
        self.assertEqual(self.client.get("/api/games?appids=abc").status_code, 422)

    def test_all_steam_requests_failing_is_503_not_mock_data(self):
        with patch.object(self.steam, "get_many", return_value=([], [{"appid": "1", "message": "fixture"}])):
            self.assertEqual(self.client.get("/api/games?appids=1091500").status_code, 503)

    def test_empty_catalog_does_not_query_steam_or_database(self):
        response = self.client.get("/api/games")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(self.calls, [])
        self.assertEqual(self.driver.queries, [])

    def catalog_anchor_rows(self, appids):
        rows = []
        for appid in appids:
            game = normalize_game(Snapshot(fixture_data(appid), {"source_url": "https://example.org/fixture"}), None)
            rows.append({"id": appid, "catalog_json": json.dumps(game), "genres": ["RPG"], "tags": [], "shared": []})
        return rows

    def editorial_selection(self):
        return json.loads((ROOT / "data/catalog/anchor_suggestions.json").read_text(encoding="utf-8"))["appids"]

    def test_anchor_suggestions_come_from_the_catalog_without_steam(self):
        appids = self.editorial_selection()
        self.driver.graph_rows = self.catalog_anchor_rows(appids)
        response = self.client.get("/api/games/anchors")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual([item["id"] for item in data["items"]], appids)
        self.assertEqual(data["source"], "neo4j")
        self.assertEqual(data["issues"], [])
        self.assertEqual(data["items"][0]["title"], f"Jogo fixture {appids[0]}")
        self.assertTrue(data["items"][0]["image_url"].startswith("https://"))
        self.assertNotIn("platforms", data["items"][0])
        self.assertEqual(self.calls, [])

    def test_anchor_suggestions_only_ask_steam_for_games_missing_from_the_catalog(self):
        appids = self.editorial_selection()
        self.driver.graph_rows = self.catalog_anchor_rows(appids[1:])
        data = self.client.get("/api/games/anchors").json()
        self.assertEqual([item["id"] for item in data["items"]], appids)
        self.assertEqual(data["source"], "mixed")
        self.assertEqual([call.url.params["appids"] for call in self.calls], [appids[0]])

    def test_anchor_suggestions_from_the_catalog_survive_steam_being_down(self):
        appids = self.editorial_selection()
        self.driver.graph_rows = self.catalog_anchor_rows(appids[1:])
        self.responses[appids[0]] = (503, {})
        response = self.client.get("/api/games/anchors")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["items"]), len(appids) - 1)
        self.assertEqual(response.json()["issues"][0]["appid"], appids[0])

    def test_anchor_suggestions_use_real_snapshots_without_hardware_queries(self):
        self.driver.error = ServiceUnavailable("fixture")
        response = self.client.get("/api/games/anchors")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["items"]), 8)
        self.assertEqual(data["selection"], "editorial")
        self.assertEqual(data["items"][0]["title"], "Jogo fixture 1091500")
        self.assertTrue(data["items"][0]["image_url"].startswith("https://"))
        self.assertEqual(len(data["items"][0]["source"]["response_sha256"]), 64)
        self.assertNotIn("platforms", data["items"][0])
        self.assertEqual(self.driver.queries, [])
        self.assertTrue(all(call.url.path.endswith("/appdetails") for call in self.calls))

    def test_anchor_suggestions_reuse_cache_and_do_not_replace_search(self):
        for _ in range(2):
            self.assertEqual(self.client.get("/api/games/anchors").status_code, 200)
        self.assertEqual(len(self.calls), 8)
        self.assertEqual(self.client.get("/api/games/search?q=outro").status_code, 200)
        self.assertEqual(len(self.calls), 9)
        self.assertEqual(self.client.get("/api/games").json()["items"], [])

    def test_anchor_suggestions_keep_available_games_when_one_fails(self):
        self.responses["1091500"] = (200, {"1091500": {"success": False}})
        response = self.client.get("/api/games/anchors")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["items"]), 7)
        self.assertEqual(response.json()["issues"][0]["appid"], "1091500")

    def test_anchor_suggestions_all_failing_do_not_return_mock_games(self):
        with patch.object(self.steam, "get_many", return_value=([], [])):
            self.assertEqual(self.client.get("/api/games/anchors").status_code, 503)

    def test_invalid_anchor_selection_does_not_contact_steam(self):
        for selection in ({"appids": ["1", "1"]}, {"appids": ["abc"]}, [], {"appids": []}):
            with patch.object(Path, "read_text", return_value=json.dumps(selection)):
                self.assertEqual(self.client.get("/api/games/anchors").status_code, 503)
        self.assertEqual(self.calls, [])

    def test_api_health_is_independent_of_steam_and_database(self):
        self.driver.error = ServiceUnavailable("fixture")
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.calls, [])
        self.assertEqual(self.driver.queries, [])

    def test_search_finds_catalog_games_ignoring_accents_case_and_word_order(self):
        self.driver.title_rows = [{"id": "620", "title": "Portal 2"}, {"id": "292030", "title": "The Witcher® 3: Wild Hunt"},
            {"id": "1145360", "title": "Hades"}, {"id": "1091500", "title": "Jogo fixture 1091500"}]
        self.search_rows = []
        data = self.client.get("/api/games/search", params={"q": "WITCHÉR 3"}).json()
        self.assertEqual(data["items"], [{"id": "292030", "title": "The Witcher® 3: Wild Hunt"}])
        self.assertEqual(data["source"], "neo4j")
        query, params = next((query, params) for query, params in self.driver.queries if "AS title" in query)
        self.assertEqual(params["format"], "steam_games_v1")

    def test_search_lists_catalog_games_first_and_adds_steam_without_duplicates(self):
        self.driver.title_rows = [{"id": "1091500", "title": "Jogo fixture 1091500"}]
        self.search_rows = [{"id": 7, "name": "Jogo fixture 7", "type": "app"},
            {"id": 1091500, "name": "Jogo fixture 1091500", "type": "app"}]
        data = self.client.get("/api/games/search", params={"q": "fixture"}).json()
        self.assertEqual([item["id"] for item in data["items"]], ["1091500", "7"])
        self.assertEqual(data["source"], "mixed")

    def test_search_keeps_catalog_results_when_steam_is_down(self):
        self.driver.title_rows = [{"id": "1091500", "title": "Jogo fixture 1091500"}]
        self.responses["search"] = (503, {})
        response = self.client.get("/api/games/search", params={"q": "fixture"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["items"], [{"id": "1091500", "title": "Jogo fixture 1091500"}])
        self.assertEqual(data["source"], "neo4j")
        self.assertTrue(data["issues"])

    def test_catalog_only_search_answers_without_waiting_for_steam(self):
        self.driver.title_rows = [{"id": "1091500", "title": "Jogo fixture 1091500"}]
        for query, items in (("fixture", [{"id": "1091500", "title": "Jogo fixture 1091500"}]), ("inexistente", [])):
            response = self.client.get("/api/games/search", params={"q": query, "source": "catalog"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"items": items, "source": "neo4j", "issues": []})
        self.assertEqual(self.calls, [])

    def test_catalog_only_search_reports_the_database_being_down(self):
        self.driver.error = ServiceUnavailable("fixture")
        response = self.client.get("/api/games/search", params={"q": "fixture", "source": "catalog"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.calls, [])

    def test_unknown_search_source_is_rejected(self):
        response = self.client.get("/api/games/search", params={"q": "fixture", "source": "outra"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.calls, [])

    def test_search_still_uses_steam_when_the_database_is_down(self):
        self.driver.error = ServiceUnavailable("fixture")
        response = self.client.get("/api/games/search", params={"q": "fixture"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [{"id": "1091500", "title": "Jogo fixture 1091500"}])

    def test_search_by_name_does_not_load_game_details(self):
        response = self.client.get("/api/games/search", params={"q": "Cyberpunk"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [{"id": "1091500", "title": "Jogo fixture 1091500"}])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0].url.params["term"], "Cyberpunk")
        self.assertNotIn("appids", self.calls[0].url.params)
        self.assertFalse(any("c.catalog_json" in query for query, _ in self.driver.queries))

    def test_search_is_cached_and_is_not_an_appid_route(self):
        for query in ("Cyberpunk", "cyberpunk"):
            self.assertEqual(self.client.get("/api/games/search", params={"q": query}).status_code, 200)
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(self.calls[0].url.path.endswith("/storesearch/"))

    def test_invalid_search_is_rejected_before_http(self):
        for query in ("a", "  ", "x" * 101):
            self.assertEqual(self.client.get("/api/games/search", params={"q": query}).status_code, 422)
        self.assertEqual(self.calls, [])

    def test_search_empty_results_do_not_create_examples(self):
        self.search_rows = []
        response = self.client.get("/api/games/search", params={"q": "inexistente"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])

    def test_search_ignores_invalid_rows_and_packages(self):
        self.search_rows += [None, {"id": 22, "type": "sub", "name": "Pacote fixture"},
            {"id": True, "type": "app", "name": "Inválido"}, self.search_rows[0]]
        data = self.client.get("/api/games/search", params={"q": "fixture"}).json()
        self.assertEqual(len(data["items"]), 1)

    def test_search_failure_is_visible_and_not_cached_as_a_game(self):
        self.responses["search"] = (429, {})
        self.assertEqual(self.client.get("/api/games/search", params={"q": "fixture"}).status_code, 503)
        del self.responses["search"]
        self.assertEqual(self.client.get("/api/games/search", params={"q": "fixture"}).status_code, 200)

    def test_discovery_only_runs_on_explicit_request(self):
        self.assertEqual(self.client.get("/api/games").json()["items"], [])
        self.assertEqual(self.calls, [])
        response = self.client.get("/api/games/discover")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([game["id"] for game in response.json()["items"]], ["10", "11"])
        self.assertEqual(len(self.calls), 3)
        self.assertIn("featuredcategories", response.json()["candidate_source"]["source_url"])

    def test_bad_memory_stays_pending_without_losing_hardware(self):
        data = fixture_data()
        data["pc_requirements"]["minimum"] = data["pc_requirements"]["minimum"].replace("8192 MB de RAM", "muita memória")
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        result = self.client.get("/api/games/1091500").json()["platforms"]["Windows"]["minimum"]
        self.assertEqual(result["requirements"], {"ram_gb": None, "cpu_score": 777, "gpu_score": 555})
        self.assertEqual(result["status"], "needs_review")

    def test_alias_uses_graph_identity_without_copied_catalog_score(self):
        context = matching_context(read_hardware(self.driver, "neo4j"))
        self.assertEqual(context["catalog"][("CPU", "amd ryzen 5 3600")]["performance_score"], 777)

    def test_http_preserves_known_alternative_without_inventing_the_unknown_model(self):
        data = fixture_data()
        data["pc_requirements"]["recommended"] = (
            "OS: Windows 11<br>Processor: AMD Ryzen 5 3600<br>Memory: 16 GB RAM"
            "<br>Graphics: NVIDIA GeForce RTX 5070 12GB or Arc fixture desconhecida"
        )
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        response = self.client.get("/api/games/1091500")
        self.assertEqual(response.status_code, 200)
        block = response.json()["platforms"]["Windows"]["recommended"]
        self.assertIsNone(block["requirements"]["gpu_score"])
        alternatives = block["hardware"]["GPU"]["alternatives"]
        self.assertEqual(alternatives[0]["performance_score"], 555)
        self.assertEqual(alternatives[1]["status"], "not_found")
        self.assertIsNone(alternatives[1]["name"])

    def test_http_boilerplate_does_not_create_empty_recommended_requirements(self):
        data = fixture_data()
        data["pc_requirements"]["recommended"] = (
            "<strong>Recommended:</strong><br>Requires a 64-bit processor and operating system"
        )
        self.responses["1091500"] = (200, {"1091500": {"success": True, "data": data}})
        response = self.client.get("/api/games/1091500")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["platforms"]["Windows"]["recommended"])


    def manual_reference_fixture(self):
        data = fixture_data("588650")
        data["pc_requirements"]["minimum"] = data["pc_requirements"]["minimum"].replace("AMD Ryzen 5 3600", "Intel i5+")
        self.responses["588650"] = (200, {"588650": {"success": True, "data": data}})
        self.driver.rows.append({"component_type": "CPU", "name": "Intel Core i5-2400",
            "performance_score": 987, "score_version": "manual_v1"})
        return data

    def test_live_steam_curation_keeps_original_and_uses_database_score(self):
        self.manual_reference_fixture()
        response = self.client.get("/api/games/588650")
        self.assertEqual(response.status_code, 200)
        block = response.json()["platforms"]["Windows"]["minimum"]
        self.assertEqual(block["requirements"]["cpu_score"], 987)
        self.assertIsNone(block["original_requirements"]["cpu_score"])
        self.assertEqual(block["curation"][0]["reference_models"], ["Intel Core i5-2400"])
        self.assertIn("Intel i5+", block["text"])

    def test_curation_cannot_approve_a_reference_absent_from_database(self):
        self.manual_reference_fixture()
        self.driver.rows = self.driver.rows[:-1]
        block = self.client.get("/api/games/588650").json()["platforms"]["Windows"]["minimum"]
        self.assertIsNone(block["requirements"]["cpu_score"])
        self.assertNotIn("curation", block)
        self.assertEqual(block["status"], "needs_review")

    def test_changed_steam_text_invalidates_the_specific_manual_reference(self):
        data = self.manual_reference_fixture()
        data["pc_requirements"]["minimum"] = data["pc_requirements"]["minimum"].replace("Intel i5+", "CPU fixture alterada")
        block = self.client.get("/api/games/588650").json()["platforms"]["Windows"]["minimum"]
        self.assertIsNone(block["requirements"]["cpu_score"])
        self.assertTrue(any("texto mudou" in issue for issue in block["issues"]))

    def test_steam_price_and_development_labels_are_not_genres_outside_the_catalog_either(self):
        data = fixture_data("10")
        data["genres"] = [{"description": "RPG"}, {"description": "Gratuitos para Jogar"}, {"description": "Early Access"}]
        game = normalize_game(Snapshot(data, {"source_url": "https://example.org/fixture"}), None)
        self.assertEqual(game["genres"], ["RPG"])
        self.assertEqual(game["genre_source"]["steam"], ["RPG"])

    def test_age_rating_goes_with_every_game_shown_in_lists_and_in_the_detail(self):
        data = fixture_data("10")
        data["ratings"] = {"dejus": {"rating": "16"}}
        game = normalize_game(Snapshot(data, {"source_url": "https://example.org/fixture"}), None)
        self.assertEqual(game["age_rating"], "16")
        self.assertIsNone(normalize_game(Snapshot(fixture_data("11"), {"source_url": "https://example.org/fixture"}), None)["age_rating"])
        self.similar_fixture()
        for item in self.client.get("/api/games/10/similar").json()["items"]:
            self.assertIn("age_rating", item)
        appids = self.editorial_selection()
        self.driver.graph_rows = self.catalog_anchor_rows(appids[1:])
        for item in self.client.get("/api/games/anchors").json()["items"]:
            self.assertIn("age_rating", item, "do catálogo e da Steam")

    def test_graph_refresh_reapplies_curation_from_original_text_with_current_scores(self):
        data = self.manual_reference_fixture()
        game = normalize_game(Snapshot(data, {"source_url": "https://example.org/fixture"}),
                              matching_context(read_hardware(self.driver, "neo4j")))
        self.driver.graph_rows = [{"id": "588650", "catalog_json": json.dumps(game),
            "genres": ["RPG"], "tags": ["Fantasia"], "shared": ["RPG"]}]
        self.driver.rows[-1]["performance_score"] = 789
        result = self.client.get("/api/games/588650").json()
        self.assertEqual(result["platforms"]["Windows"]["minimum"]["requirements"]["cpu_score"], 789)
        self.assertIsNone(result["platforms"]["Windows"]["minimum"]["original_requirements"]["cpu_score"])
        self.assertEqual(result["min_cpu_score"], 789)
        self.assertEqual(self.calls, [])

    def test_discovery_does_not_truncate_the_enlarged_catalog_at_thirty_candidates(self):
        self.graph_fixture("620")
        self.client.get("/api/games/discover", params={"anchor_ids": "1091500,292030"})
        params = next(params for query, params in self.driver.queries if "c.catalog_json" in query)
        self.assertEqual(params["limit"], 250)


class SteamCacheTests(unittest.TestCase):
    def test_parallel_same_appid_shares_one_http_request(self):
        calls, lock = [], Lock()
        def handler(request):
            with lock: calls.append(request)
            time.sleep(0.03)
            return httpx.Response(200, json={"1091500": {"success": True, "data": fixture_data()}})
        steam = SteamClient(httpx.Client(transport=httpx.MockTransport(handler)), min_interval=0)
        self.addCleanup(steam.close)
        with ThreadPoolExecutor(max_workers=6) as pool:
            snapshots = list(pool.map(steam.get, ["1091500"] * 6))
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(snapshot.data["steam_appid"] == 1091500 for snapshot in snapshots))

    def test_lru_cache_has_a_bound(self):
        def handler(request):
            appid = request.url.params["appids"]
            return httpx.Response(200, json={appid: {"success": True, "data": fixture_data(appid)}})
        steam = SteamClient(httpx.Client(transport=httpx.MockTransport(handler)), min_interval=0, max_entries=2)
        self.addCleanup(steam.close)
        for appid in ("1", "2", "3"): steam.get(appid)
        self.assertLessEqual(len(steam.cache), 2)
        self.assertNotIn("1", steam.cache)


if __name__ == "__main__":
    unittest.main(verbosity=2)
