"""Coletor de preços sem rede e sem Neo4j: respostas da ITAD e banco são simulados."""
import io
import json
import unittest
from unittest.mock import patch
import urllib.error

import update_prices as prices

KEY = "chave-ficticia"


def money(cents, currency="BRL"):
    return {"amount": cents / 100, "amountInt": cents, "currency": currency}


def deal(shop, cents, regular=None, **extra):
    regular = cents if regular is None else regular
    return {"shop": {"id": shop, "name": "x"}, "price": money(cents), "regular": money(regular), "cut": round(100 * (1 - cents / regular)) if regular else 0,
            "voucher": None, "timestamp": "2026-12-10T15:06:29+01:00", "expiry": None, "url": "https://itad.link/abc/?app=afiliado", **extra}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def failure(code, headers=None):
    return urllib.error.HTTPError("https://api.isthereanydeal.com/x", code, "erro", headers or {}, None)


class FakeSession:
    def __init__(self, games):
        self.games, self.written, self.queries = games, None, []

    def run(self, query, **params):
        self.queries.append(query)
        if "rows" in params:
            self.written = params
        games = self.games

        class Result:
            def data(self):
                return games

            def consume(self):
                return None
        return Result()

    def execute_write(self, function):
        return function(self)


class OfferTests(unittest.TestCase):
    def test_offer_keeps_price_link_and_expiry_as_the_source_sent(self):
        offer = prices.offer_from(deal(35, 5995, 19990, expiry="2027-01-07T17:00:00+01:00"))
        self.assertEqual((offer["store_id"], offer["store"]), (35, "GOG"))
        self.assertEqual((offer["props"]["price"], offer["props"]["regular"], offer["props"]["cut"]), (59.95, 199.9, 70))
        self.assertEqual(offer["props"]["url"], "https://itad.link/abc/?app=afiliado")
        self.assertEqual(offer["props"]["expires_at"], 1799337600)

    def test_free_game_is_zero_and_missing_expiry_is_omitted(self):
        offer = prices.offer_from(deal(16, 0, 0))
        self.assertEqual(offer["props"]["price"], 0.0)
        self.assertNotIn("expires_at", offer["props"])

    def test_anything_doubtful_is_dropped(self):
        for bad in (deal(999, 100), deal(35, 100, voucher="CUPOM10"), deal(35, 100, price=money(100, "USD")),
                    deal(35, 100, price={"amount": 1.0, "currency": "BRL"}), deal(35, 100, url="http://itad.link/a"),
                    deal(35, 100, url="https://itad.link.golpe.example/a"), deal(35, 100, url=None), {}):
            self.assertIsNone(prices.offer_from(bad), bad)


class CollectTests(unittest.TestCase):
    def fake(self, lookup, answer):
        calls = []

        def request(path, key, body):
            calls.append((path, body))
            return lookup if path.startswith("/lookup") else answer
        return request, calls

    def test_matches_by_steam_id_and_keeps_the_cheapest_offer_per_store(self):
        request, calls = self.fake({"app/10": "u-10", "app/20": None},
                                   [{"id": "u-10", "historyLow": {"all": money(4990)}, "deals": [deal(61, 9990), deal(61, 7990, 9990), deal(50, 8990)]}])
        rows = prices.collect(["10", "20"], KEY, request)
        self.assertEqual(calls[0], ("/lookup/id/shop/61/v1", ["app/10", "app/20"]))
        self.assertEqual(calls[1][1], ["u-10"], "jogo desconhecido não vai na consulta de preços")
        self.assertIn("vouchers=false", calls[1][0])
        self.assertEqual({o["store"]: o["props"]["price"] for o in rows[0]["offers"]}, {"Steam": 79.9, "Nuuvem": 89.9})
        self.assertEqual((rows[0]["low"], rows[1]["offers"], rows[1]["itad_id"]), (49.9, [], None))

    def test_120_games_need_only_four_requests(self):
        ids = [str(i) for i in range(1, 121)]
        request, calls = self.fake({f"app/{i}": f"u-{i}" for i in ids}, [])
        self.assertEqual(len(prices.collect(ids, KEY, request)), 120)
        self.assertEqual(len(calls), 4)


class UpdateTests(unittest.TestCase):
    def test_recent_prices_are_not_fetched_again(self):
        session = FakeSession([{"id": "10", "checked_at": 900}, {"id": "20", "checked_at": 950}])
        report = prices.update(session, KEY, 1000, 500, request=lambda *a: self.fail("não pode consultar"))
        self.assertEqual((report["action"], report["next_in"]), ("preços já estavam em dia", 400))

    def test_empty_answer_keeps_the_previous_prices(self):
        session = FakeSession([{"id": "10", "checked_at": None}])
        with self.assertRaisesRegex(prices.PriceError, "mantidos"):
            prices.update(session, KEY, 1000, 500, request=lambda path, key, body: {"app/10": "u"} if "lookup" in path else [])
        self.assertIsNone(session.written)

    def test_new_prices_are_written_with_the_check_date(self):
        session = FakeSession([{"id": "10", "checked_at": None}])
        report = prices.update(session, KEY, 1000, 500,
                               request=lambda path, key, body: {"app/10": "u"} if "lookup" in path else [{"id": "u", "deals": [deal(35, 5995, 19990)]}])
        self.assertEqual((report["offers"], report["without_offers"]), ({"GOG": 1}, 0))
        self.assertEqual((session.written["now"], session.written["rows"][0]["id"]), (1000, "10"))


    def test_steam_zero_is_only_free_when_steam_says_so(self):
        session = FakeSession([{"id": "10", "steam_price": None, "checked_at": None}, {"id": "20", "steam_price": 0.0, "checked_at": None},
                               {"id": "30", "steam_price": 50.0, "checked_at": None}])
        answer = [{"id": "u10", "deals": [deal(61, 0, 0), deal(16, 0, 0)]}, {"id": "u20", "deals": [deal(61, 0, 0)]},
                  {"id": "u30", "deals": [deal(61, 0, 5000)]}]
        prices.update(session, KEY, 1000, 500, request=lambda path, key, body:
                      {f"app/{i}": f"u{i}" for i in (10, 20, 30)} if "lookup" in path else answer)
        self.assertEqual([[o["store"] for o in row["offers"]] for row in session.written["rows"]], [["Epic Games"], ["Steam"], ["Steam"]])


class CallTests(unittest.TestCase):
    def test_waits_what_the_server_asks_and_retries(self):
        answers, waits = [failure(429, {"Retry-After": "7"}), Response(b'{"ok": true}')], []

        def opener(request, timeout):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.assertEqual(prices.call("/x", KEY, [], opener=opener, sleep=waits.append), {"ok": True})
        self.assertEqual(waits, [7])

    def test_refused_key_stops_at_once_and_never_appears_in_the_message(self):
        def opener(request, timeout):
            raise failure(403)
        with self.assertRaises(prices.PriceError) as error:
            prices.call("/x", KEY, [], opener=opener, sleep=lambda s: self.fail("não deve tentar de novo"))
        self.assertIn("ITAD_API_KEY", str(error.exception))
        self.assertNotIn(KEY, str(error.exception))

    def test_without_a_key_it_ends_well_and_touches_nothing(self):
        with patch.dict("os.environ", {"ITAD_API_KEY": ""}), patch.object(prices, "run_once", side_effect=AssertionError), patch("builtins.print") as out:
            self.assertEqual(prices.main(["--every-hours", "12"]), 0)
        self.assertIn("desligados", json.loads(out.call_args.args[0])["action"])


if __name__ == "__main__":
    unittest.main()
