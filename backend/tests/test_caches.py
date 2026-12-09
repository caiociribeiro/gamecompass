"""Caches por processo: mesmos resultados de antes, cópias independentes e invalidação quando a entrada muda."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from app.services import hardware as hw
from app.services.affinity import fold
from app.services.hardware import catalog_files, matching_context, requirements_block, _requirements_block
from test_catalog import fixture_data, fixture_rows


def fixture_hardware():
    """Peças fixture no formato de read_hardware; as notas não são benchmarks reais."""
    result = {"CPU": [], "GPU": [], "score_version": "manual_v1", "source": "neo4j"}
    for row in fixture_rows():
        result[row["component_type"]].append({"id": row["name"], "name": row["name"], "vendor": "Fixture",
            "performance_score": row["performance_score"], "score_version": row["score_version"]})
    return result


TEXT = fixture_data()["pc_requirements"]["minimum"]


class FileCacheTests(unittest.TestCase):
    def setUp(self):
        hw._FILES_CACHE.clear()
        self.addCleanup(hw._FILES_CACHE.clear)

    def test_catalog_files_are_read_once_and_context_is_unchanged(self):
        first = matching_context(fixture_hardware())
        self.assertIs(catalog_files(), catalog_files())
        second = matching_context(fixture_hardware())
        self.assertEqual(first, second)

    def test_changed_file_is_read_again(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        for path in hw.CATALOG_FILES.values():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(hw.ROOT / path, root / path)
        with patch.object(hw, "ROOT", root):
            before = catalog_files()
            aliases = root / hw.CATALOG_FILES["aliases"]
            # Mesmo conteúdo com outra formatação: muda o tamanho e o hash, não os aliases.
            aliases.write_text(json.dumps(json.loads(aliases.read_text(encoding="utf-8")), indent=1), encoding="utf-8")
            after = catalog_files()
        self.assertIsNot(before, after)
        self.assertNotEqual(before["aliases_sha256"], after["aliases_sha256"])
        self.assertEqual(before["aliases"], after["aliases"])


class RequirementsCacheTests(unittest.TestCase):
    def setUp(self):
        hw._REQUIREMENTS_CACHE.clear()
        self.addCleanup(hw._REQUIREMENTS_CACHE.clear)
        self.context = matching_context(fixture_hardware())

    def block(self, context=None):
        return requirements_block(TEXT, context or self.context, appid="1091500", platform="Windows", level="minimum")

    def test_cached_block_equals_a_fresh_interpretation(self):
        fresh = _requirements_block(TEXT, self.context, appid="1091500", platform="Windows", level="minimum")
        self.assertEqual(self.block(), fresh)
        self.assertEqual(self.block(), fresh)
        self.assertEqual(len(hw._REQUIREMENTS_CACHE), 1)

    def test_each_call_gets_its_own_copy(self):
        first = self.block()
        first["requirements"]["cpu_score"] = -1
        first["issues"].append("alterado pelo chamador")
        second = self.block()
        self.assertNotEqual(second["requirements"]["cpu_score"], -1)
        self.assertNotIn("alterado pelo chamador", second["issues"])

    def test_new_database_scores_are_not_served_from_the_old_entry(self):
        before = self.block()
        hardware = fixture_hardware()
        hardware["CPU"][0]["performance_score"] = 901
        after = self.block(matching_context(hardware))
        self.assertEqual(after["requirements"]["cpu_score"], 901)
        self.assertNotEqual(before["requirements"]["cpu_score"], 901)
        self.assertEqual(len(hw._REQUIREMENTS_CACHE), 2)

    def test_cache_is_bounded(self):
        with patch.object(hw, "REQUIREMENTS_CACHE_SIZE", 2):
            for appid in ("1", "2", "3"):
                requirements_block(TEXT, self.context, appid=appid, platform="Windows", level="minimum")
        self.assertEqual(len(hw._REQUIREMENTS_CACHE), 2)

    def test_without_context_nothing_is_cached(self):
        requirements_block(TEXT, None, appid="1", platform="Windows", level="minimum")
        self.assertEqual(len(hw._REQUIREMENTS_CACHE), 0)


class FoldCacheTests(unittest.TestCase):
    def test_fold_keeps_its_result(self):
        self.assertEqual(fold("Pokémon Ação"), "pokemon acao")
        self.assertEqual(fold("Pokémon Ação"), "pokemon acao")


if __name__ == "__main__":
    unittest.main()
