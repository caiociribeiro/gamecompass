"""Cache e cabeçalhos das respostas: listas públicas são reaproveitadas, dados da conta nunca."""
import unittest
from unittest.mock import patch

from neo4j.exceptions import ServiceUnavailable

import test_catalog


class HttpHeaderTests(unittest.TestCase):
    def setUp(self):
        test_catalog.CatalogTests.setUp(self)
        prices = patch("app.catalog_routes.read_prices", return_value={})
        prices.start()
        self.addCleanup(prices.stop)

    def test_public_lists_are_reused_until_they_change(self):
        for path in ("/api/hardware", "/api/prices", "/api/games/anchors"):
            with self.subTest(path):
                first = self.client.get(path)
                self.assertEqual(first.status_code, 200)
                self.assertEqual(first.headers["cache-control"], "public, max-age=300")
                again = self.client.get(path, headers={"If-None-Match": first.headers["etag"]})
                self.assertEqual((again.status_code, again.content), (304, b""))
                self.assertEqual(again.headers["etag"], first.headers["etag"])
                self.assertEqual(self.client.get(path, headers={"If-None-Match": '"outro"'}).json(), first.json())

    def test_etag_accepts_the_weak_form_and_lists(self):
        etag = self.client.get("/api/hardware").headers["etag"]
        for value in (etag.removeprefix("W/"), f'"x", {etag}', "*"):
            self.assertEqual(self.client.get("/api/hardware", headers={"If-None-Match": value}).status_code, 304, value)

    def test_changed_hardware_gets_a_new_etag(self):
        etag = self.client.get("/api/hardware").headers["etag"]
        self.driver.rows[0]["performance_score"] = 901
        changed = self.client.get("/api/hardware", headers={"If-None-Match": etag})
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(changed.headers["etag"], etag)

    def test_incomplete_or_failed_lists_are_not_stored(self):
        self.responses["1091500"] = (503, {})
        partial = self.client.get("/api/games/anchors")
        self.assertTrue(partial.json()["issues"])
        self.assertEqual(partial.headers["cache-control"], "no-store")
        self.driver.error = ServiceUnavailable("fixture")
        failed = self.client.get("/api/hardware")
        self.assertEqual((failed.status_code, failed.headers["cache-control"]), (503, "no-store"))

    def test_everything_else_is_not_stored_and_declares_its_type(self):
        for path in ("/api/auth/me", "/api/games/search?q=fixture", "/health", "/api/nao-existe"):
            response = self.client.get(path)
            self.assertEqual(response.headers["cache-control"], "no-store", path)
            self.assertEqual(response.headers["x-content-type-options"], "nosniff", path)


if __name__ == "__main__":
    unittest.main()
