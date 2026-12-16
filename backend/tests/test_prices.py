"""Rotas de preço: ordenação, formato enxuto da lista e o que não pode aparecer como preço atual."""
import os
import time
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from neo4j import GraphDatabase
from neo4j.exceptions import ServiceUnavailable

from app.core.config import settings
from app.main import app
from app.services.prices import MAX_AGE, read_prices
from test_catalog import FakeDriver, FakeResult


def row(gid, store, price, regular=None, **offer):
    regular = price if regular is None else regular
    return {"id": gid, "low": 10.0, "store": store, "offer": {"price": price, "regular": regular, "cut": round(100 * (1 - price / regular)),
            "url": f"https://itad.link/{store}", "checked_at": 1000, **offer}}


class PriceDriver(FakeDriver):
    price_rows = ()

    def run(self, query, **params):
        if "SOLD_AT" not in query:
            return super().run(query, **params)
        if self.error:
            raise self.error
        self.queries.append((query, params))
        return FakeResult([r for r in self.price_rows if not params["ids"] or r["id"] in params["ids"]])


class PriceApiTests(unittest.TestCase):
    def setUp(self):
        self.driver = PriceDriver()
        self.driver.price_rows = [row("10", "Steam", 199.9), row("10", "GOG", 59.95, 199.9), row("10", "Epic Games", 59.95, 199.9), row("20", "Steam", 30.0)]
        patcher = patch("app.main.GraphDatabase.driver", return_value=self.driver)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_list_brings_only_the_cheapest_offer_without_links(self):
        data = self.client.get("/api/prices").json()
        self.assertEqual(data["items"]["10"], {"store": "Epic Games", "price": 59.95, "regular": 199.9, "cut": 70, "stores": 3})
        self.assertEqual(data["items"]["20"]["stores"], 1)
        self.assertEqual(data["source"]["name"], "IsThereAnyDeal")

    def test_game_brings_every_store_from_cheapest_to_dearest(self):
        data = self.client.get("/api/games/10/prices").json()
        self.assertEqual([o["store"] for o in data["offers"]], ["Epic Games", "GOG", "Steam"])
        self.assertEqual((data["lowest_ever"], data["checked_at"], data["offers"][1]["url"]), (10.0, 1000, "https://itad.link/GOG"))
        self.assertEqual(self.client.get("/api/games/99/prices").json()["offers"], [])
        self.assertEqual(self.client.get("/api/games/abc/prices").status_code, 422)

    def test_query_limits_age_and_expiry(self):
        self.client.get("/api/prices")
        params = self.driver.queries[-1][1]
        self.assertEqual(params["now"] - params["fresh"], MAX_AGE)

    def test_database_failure_is_a_503(self):
        self.driver.error = ServiceUnavailable("fixture")
        self.assertEqual(self.client.get("/api/prices").status_code, 503)


@unittest.skipUnless(os.getenv("GAMECOMPASS_TEST_NEO4J") == "1", "Defina GAMECOMPASS_TEST_NEO4J=1 com o Neo4j ativo para executar.")
class PriceNeo4jTests(unittest.TestCase):
    def test_expired_and_old_offers_are_hidden(self):
        driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
        self.addCleanup(driver.close)
        tag, now = uuid.uuid4().hex, int(time.time())
        gid = f"teste-{tag}"
        with driver.session(database=settings.neo4j_database) as session:
            self.addCleanup(lambda: driver.session(database=settings.neo4j_database).run(
                "MATCH (n) WHERE n.teste = $tag DETACH DELETE n", tag=tag).consume())
            session.run("CREATE (g:Game {id: $gid, teste: $tag}) WITH g UNWIND $offers AS o"
                        " CREATE (g)-[r:SOLD_AT]->(:Store {id: o.name + $tag, name: o.name, teste: $tag}) SET r = o.props", gid=gid, tag=tag, offers=[
                {"name": name, "props": {"price": price, "regular": 100.0, "cut": 0, "url": "https://itad.link/x", "checked_at": checked, **extra}}
                for name, price, checked, extra in (("vale", 50.0, now, {}), ("vale até amanhã", 40.0, now, {"expires_at": now + 86400}),
                                                    ("vencida", 1.0, now, {"expires_at": now - 1}), ("consulta antiga", 2.0, now - MAX_AGE - 1, {}))]).consume()
        found = read_prices(driver, settings.neo4j_database, now, [gid])[gid]
        self.assertEqual([o["store"] for o in found["offers"]], ["vale até amanhã", "vale"])


if __name__ == "__main__":
    unittest.main()
