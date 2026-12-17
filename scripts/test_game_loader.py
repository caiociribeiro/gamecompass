"""Integração real: python scripts/test_game_loader.py --integration.

Usa NEO4J_*; cria identificadores exclusivos e remove somente suas fixtures.
Não limpa o catálogo nem remove constraints existentes.
"""

from copy import deepcopy
import os
import sys
import unittest
from unittest.mock import patch
import uuid

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError

from game_catalog import FIELDS, FORMAT, OWNER, hardware_digest
import seed_catalog
from load_games import create_constraints, prepare_payload, write_games


@unittest.skipUnless("--integration" in sys.argv, "Use --integration com Neo4j ativo.")
class GameLoaderIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        password = os.getenv("NEO4J_PASSWORD")
        if not password:
            raise ValueError("Defina NEO4J_PASSWORD para a integração.")
        cls.driver = GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            auth=(os.getenv("NEO4J_USER", "neo4j"), password), max_transaction_retry_time=1)
        cls.database = os.getenv("NEO4J_DATABASE", "neo4j")
        try:
            cls.driver.verify_connectivity()
            with cls.driver.session(database=cls.database) as session:
                session.execute_write(create_constraints)
        except Exception:
            cls.driver.close()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.driver.close()

    def query(self, cypher, **params):
        with self.driver.session(database=self.database) as session:
            return session.run(cypher, **params).data()

    def setUp(self):
        self.token = "__gc_game_test_" + uuid.uuid4().hex
        self.names = [self.token + suffix for suffix in ("_CPU", "_GPU", "_genre1", "_genre2", "_genre3", "_tag1", "_tag2", "_tag3", "_foreign")]
        # Reserva AppIDs ainda ausentes antes de registrar a limpeza.
        while True:
            start = 9_000_000_000 + uuid.uuid4().int % 900_000_000
            self.ids = [str(start + i) for i in range(4)]
            if not self.query("MATCH (g:Game) WHERE g.id IN $ids RETURN g.id", ids=self.ids):
                break
        self.addCleanup(self.cleanup)
        self.query("UNWIND $ids AS id CREATE (:Game {id:id, test_run:$token})", ids=self.ids, token=self.token)
        hardware = [{"component_type": kind, "name": self.names[i], "performance_score": score, "score_version": "manual_v1"}
            for i, (kind, score) in enumerate((("CPU", 100), ("GPU", 200)))]
        for row in hardware:
            kind = row["component_type"]  # Constante fechada CPU/GPU, nunca entrada livre.
            self.query(f"CREATE (h:{kind}) SET h = $props", props={key: value for key, value in row.items() if key != "component_type"})
        games = []
        for i, appid in enumerate(self.ids):
            game = {"id": appid, "title": f"Fixture {i} {self.token}", "price": 1.0,
                **{field: None for field in FIELDS}, "genres": [self.names[2 + (0 if i < 2 else i - 1)]],
                "themes": [self.names[5 + (i % 3)]], "themes_status": "classified",
                "platforms": {name: {"native_support": True, "minimum": None, "recommended": None} for name in ("Windows", "macOS", "Linux")},
                "source": {"source_url": "https://store.steampowered.com/api/appdetails", "collected_at": "2026-10-30T00:00:00Z", "response_sha256": "a" * 64},
                "issues": ["Fixture fictícia sem requisitos."], "status": "needs_review"}
            games.append(game)
        games[2]["themes"] = games[0]["themes"][:]
        games[3]["themes"] = [self.names[7]]
        self.data = {"schema_version": FORMAT, "score_version": "manual_v1", "currency": "BRL", "hardware": hardware,
            "hardware_sha256": hardware_digest(hardware), "games": games,
            **{key: "b" * 64 for key in ("catalog_sha256", "aliases_sha256", "selection_sha256")}}

    def cleanup(self):
        self.query("MATCH (g:Game {test_run:$token}) DETACH DELETE g", token=self.token)
        self.query("MATCH (s:Studio) WHERE s.id CONTAINS $token DETACH DELETE s", token=self.token)
        self.query("MATCH (n) WHERE (n:CPU OR n:GPU OR n:Genre OR n:Tag) AND n.name IN $names DETACH DELETE n", names=self.names)

    def load(self, data=None, rows=None):
        data = self.data if data is None else data
        with self.driver.session(database=self.database) as session:
            return session.execute_write(write_games, data, prepare_payload(data) if rows is None else rows)

    def counts(self):
        return self.query("MATCH (g:Game) WHERE g.id IN $ids OPTIONAL MATCH (g)-[r]->() RETURN count(DISTINCT g) AS games, count(r) AS edges", ids=self.ids)[0]

    def test_old_genre_names_in_profiles_and_history_are_converted_without_repeating(self):
        self.addCleanup(self.query, "MATCH (n) WHERE (n:User OR n:SuggestionRun) AND n.id STARTS WITH $token DETACH DELETE n", token=self.token)
        self.query("CREATE (:User {id: $token + 'a', email: $token + 'a', genres: ['RPG', 'Corridas', 'Corrida', 'Desporto']}),"
                   " (:User {id: $token + 'b', email: $token + 'b', genres: ['RPG']}), (:User {id: $token + 'c', email: $token + 'c'}),"
                   " (:SuggestionRun {id: $token + 'd', genres: ['Multijogador Massivo Online (MMO)']}),"
                   " (:Genre {name: $name})", token=self.token, name=self.names[4])
        for _ in range(2):
            with self.driver.session(database=self.database) as session:
                seed_catalog.convert_old_genres(session)
        rows = self.query("MATCH (n) WHERE (n:User OR n:SuggestionRun) AND n.id STARTS WITH $token RETURN n.genres AS genres ORDER BY n.id", token=self.token)
        self.assertEqual([row["genres"] for row in rows],
                         [["RPG", "Corrida", "Esportes"], ["RPG"], None, ["Multijogador Massivo"]])
        self.assertEqual(self.query("MATCH (g:Genre {name: $name}) RETURN g", name=self.names[4]), [], "gênero sem jogo sai do banco")

    def test_only_loose_parts_out_of_the_catalog_are_removed(self):
        self.load()
        loose, owned = self.token + "_loose", self.token + "_owned"
        self.names += [loose, owned]
        self.addCleanup(self.query, "MATCH (u:User {id: $token}) DETACH DELETE u", token=self.token)
        self.query("CREATE (:CPU {name: $loose}), (:GPU {name: $loose}), (:GPU {name: $owned}),"
                   " (:User {id: $token, email: $token, hw_gpu: $owned})", loose=loose, owned=owned, token=self.token)
        kept = [row["name"] for row in self.query("MATCH (h) WHERE h:CPU OR h:GPU RETURN h.name AS name") if row["name"] not in (loose, owned)]
        with self.driver.session(database=self.database) as session:
            self.assertEqual(seed_catalog.remove_stale_parts(session, kept), {"removed_parts": 2})
            self.assertEqual(seed_catalog.remove_stale_parts(session, kept), {"removed_parts": 0})
        left = {row["name"] for row in self.query("MATCH (h) WHERE (h:CPU OR h:GPU) AND h.name STARTS WITH $token RETURN h.name AS name", token=self.token)}
        self.assertIn(owned, left, "peça no perfil de alguém fica")
        self.assertNotIn(loose, left)

    def test_repeated_load_keeps_node_and_edge_counts(self):
        self.load()
        before = self.counts()
        self.load()
        self.assertEqual(before, {"games": 4, "edges": 8})
        self.assertEqual(self.counts(), before)

    def test_tag_update_preserves_foreign_edges_and_omitted_games(self):
        self.load()
        self.query("MATCH (g:Game {id:$id}) MERGE (t:Tag {name:$tag}) CREATE (g)-[:HAS_TAG {source:'external'}]->(t)", id=self.ids[0], tag=self.names[8])
        changed = deepcopy(self.data)
        changed["games"] = changed["games"][:1]
        changed["games"][0]["themes"] = [self.names[6]]
        self.load(changed)
        rows = self.query("MATCH (:Game {id:$id})-[r:HAS_TAG]->(t) RETURN t.name AS name, r.source AS source", id=self.ids[0])
        self.assertEqual({(r["name"], r["source"]) for r in rows}, {(self.names[6], OWNER), (self.names[8], "external")})
        self.assertEqual(self.query("MATCH (:Game {id:$id})-[r]->() RETURN count(r) AS n", id=self.ids[1])[0]["n"], 2)

    def test_stale_or_missing_hardware_rejects_all_game_updates(self):
        self.load()
        self.query("MATCH (h:GPU {name:$name}) SET h.performance_score=201", name=self.names[1])
        changed = deepcopy(self.data)
        changed["games"][0]["title"] = "Não deve persistir"
        with self.assertRaisesRegex(ValueError, "mesmo catálogo"):
            self.load(changed)
        title = self.query("MATCH (g:Game {id:$id}) RETURN g.title AS title", id=self.ids[0])[0]["title"]
        self.assertEqual(title, self.data["games"][0]["title"])

    def test_database_error_rolls_back_previous_game_and_edges(self):
        self.load()
        rows = prepare_payload(self.data)
        rows[0]["properties"]["title"] = "Não deve persistir"
        rows[-1]["properties"]["invalid_property"] = {"map": "Neo4j não aceita mapas como propriedade"}
        with self.assertRaises(Neo4jError):
            self.load(rows=rows)
        self.assertEqual(self.counts(), {"games": 4, "edges": 8})
        self.assertEqual(self.query("MATCH (g:Game {id:$id}) RETURN g.title AS title", id=self.ids[0])[0]["title"], self.data["games"][0]["title"])

    def graph_data(self):
        """Dois jogos do mesmo estúdio; o primeiro pede as duas peças da fixture no mínimo do Windows."""
        data = deepcopy(self.data)
        studio = self.token.upper()
        data["games"][0]["developer"] = f"{studio}, Inc., Apoio {self.token} (Mac)"
        data["games"][1]["developer"] = f"{studio}, Inc."
        data["games"][0]["platforms"]["Windows"]["minimum"] = {"hardware": {kind: {"alternatives": [
            {"status": "matched", "name": self.names[i]}, {"status": "not_found", "name": None}]} for i, kind in enumerate(("CPU", "GPU"))}}
        return data

    def load_graph(self, data):
        # Só a gravação interessa aqui; validate_catalog exigiria um bloco de requisitos completo.
        with patch("load_games.validate_catalog"):
            return self.load(data, prepare_payload(data))

    def requires(self):
        return self.query("MATCH (g:Game)-[r:REQUIRES]->(h) WHERE g.id IN $ids RETURN labels(h)[0] AS kind, h.name AS name,"
                          " r.platform AS platform, r.level AS level ORDER BY kind", ids=self.ids)

    def test_studios_and_parts_are_linked_once_and_follow_the_catalog(self):
        data = self.graph_data()
        self.load_graph(data)
        self.load_graph(data)
        self.assertEqual(self.requires(), [{"kind": kind, "name": self.names[i], "platform": "Windows", "level": "minimum"}
                                           for i, kind in enumerate(("CPU", "GPU"))])
        studios = "MATCH (g:Game)-[r:MADE_BY]->(s:Studio) WHERE g.id IN $ids RETURN s.id AS id, r.lead AS lead, count(g) AS games ORDER BY games DESC"
        self.assertEqual(self.query(studios, ids=self.ids), [
            {"id": f"{self.token}, inc.", "lead": True, "games": 2}, {"id": f"apoio {self.token}", "lead": False, "games": 1}])
        data["games"][0]["developer"] = ""
        data["games"][0]["platforms"]["Windows"]["minimum"] = None
        self.load_graph(data)
        self.assertEqual(self.requires(), [])
        self.assertEqual([row["id"] for row in self.query("MATCH (s:Studio) WHERE s.id CONTAINS $token RETURN s.id AS id", token=self.token)],
                         [f"{self.token}, inc."], "estúdio sem jogo sai do grafo")

    def test_requirement_naming_a_missing_part_rolls_everything_back(self):
        self.load()
        data = self.graph_data()
        data["games"][0]["title"] = "Não deve persistir"
        data["games"][0]["platforms"]["Windows"]["minimum"]["hardware"]["GPU"]["alternatives"][0]["name"] = self.token + "_inexistente"
        with self.assertRaisesRegex(ValueError, "GPU que não está no Neo4j"):
            self.load_graph(data)
        self.assertEqual(self.counts(), {"games": 4, "edges": 8})
        self.assertEqual(self.query("MATCH (g:Game {id:$id}) RETURN g.title AS title", id=self.ids[0])[0]["title"], self.data["games"][0]["title"])

    def test_unknown_requirement_removes_old_score(self):
        self.query("MATCH (g:Game {id:$id}) SET g.min_cpu_score=999", id=self.ids[0])
        self.load()
        self.assertIsNone(self.query("MATCH (g:Game {id:$id}) RETURN g.min_cpu_score AS score", id=self.ids[0])[0]["score"])


if __name__ == "__main__":
    unittest.main(argv=[arg for arg in sys.argv if arg != "--integration"], verbosity=2)
