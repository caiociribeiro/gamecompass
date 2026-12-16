"""Consulta de candidatos no Neo4j real.

Roda com GAMECOMPASS_TEST_NEO4J=1 e o Neo4j do Compose ativo. Cria jogos próprios, com
identificadores que a Steam não usa, e apaga tudo no fim.
"""
import json
import os
import unittest

from neo4j import GraphDatabase

from app.core.config import settings
from app.services.game_graph import read_graph_games

PREFIX = "gc-consulta-"
# id: (título, gêneros, temáticas)
GAMES = {
    "a1": ("Âncora 1", ["G1", "G2"], ["T1"]),
    "a2": ("Âncora 2", ["G2"], ["T2"]),
    "c1": ("Beta", ["G1", "G2"], ["T1", "T2"]),
    "c2": ("Alfa", ["G2"], ["T3"]),
    "c3": ("Gama", ["G2"], []),
    "c4": ("Delta", ["G3"], ["T3"]),
    "c5": ("Épsilon", ["G4"], ["T4"]),
    "c6": ("Zeta", [], []),
}


def name(value):
    return PREFIX + value


@unittest.skipUnless(os.getenv("GAMECOMPASS_TEST_NEO4J") == "1", "Defina GAMECOMPASS_TEST_NEO4J=1 com o Neo4j ativo para executar.")
class CandidateQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
        cls.addClassCleanup(cls.driver.close)
        cls.addClassCleanup(cls.clean)
        cls.clean()
        rows = [{"id": name(key), "title": title, "genres": [name(g) for g in genres], "tags": [name(t) for t in tags],
                 "json": json.dumps({"id": name(key), "title": title, "platforms": {}})} for key, (title, genres, tags) in GAMES.items()]
        cls.run_query("""UNWIND $rows AS row
            CREATE (g:Game {id: row.id, title: row.title, catalog_format: 'steam_games_v1', catalog_json: row.json})
            FOREACH (n IN row.genres | MERGE (x:Genre {name: n}) CREATE (g)-[:HAS_GENRE]->(x))
            FOREACH (n IN row.tags | MERGE (x:Tag {name: n}) CREATE (g)-[:HAS_TAG]->(x))""", rows=rows)

    @classmethod
    def run_query(cls, query, **params):
        return cls.driver.execute_query(query, params, database_=settings.neo4j_database).records

    @classmethod
    def clean(cls):
        cls.run_query("MATCH (n) WHERE (n:Game AND n.id STARTS WITH $p) OR ((n:Genre OR n:Tag) AND n.name STARTS WITH $p) DETACH DELETE n", p=PREFIX)

    def read(self, **options):
        found = read_graph_games(self.driver, settings.neo4j_database, **options)
        return [game for game in found if game["id"].startswith(PREFIX)]

    def test_candidates_share_a_facet_with_the_anchors_or_the_choices(self):
        found = self.read(anchors=[name("a1"), name("a2")], genres=[name("G3")], tags=[], related=True)
        # Mais características em comum primeiro; depois, pelo título. As âncoras ficam de fora.
        self.assertEqual([game["id"] for game in found], [name(k) for k in ("c1", "c2", "c3", "c4")])
        self.assertEqual([sorted(game["shared_facets"]) for game in found],
                         [[name(f) for f in ("G1", "G2", "T1", "T2")], [name("G2")], [name("G2")], []])
        self.assertEqual(sorted(found[0]["genres"]), [name("G1"), name("G2")])
        self.assertEqual(sorted(found[0]["themes"]), [name("T1"), name("T2")])

    def test_chosen_theme_brings_games_without_anchors(self):
        self.assertEqual([g["id"] for g in self.read(tags=[name("T4")], related=True)], [name("c5")])

    def test_ids_bring_exactly_those_games_even_without_facets(self):
        found = self.read(ids=[name("c6"), name("a1")])
        self.assertEqual({g["id"] for g in found}, {name("c6"), name("a1")})
        self.assertEqual([g["shared_facets"] for g in found], [[], []])


if __name__ == "__main__":
    unittest.main()
