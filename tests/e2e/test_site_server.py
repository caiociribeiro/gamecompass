"""Confere o servidor do site (nginx) de verdade: rotas, cache, cabeçalhos e limite de pedidos.

Só a biblioteca padrão. Não cria conta nem grava nada. Funciona mesmo sem a API no ar:

    GAMECOMPASS_SITE=http://127.0.0.1:5173 python tests/e2e/test_site_server.py

O teste do limite gasta a cota deste endereço por alguns segundos.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import unittest
import urllib.error
import urllib.request

SITE = os.getenv("GAMECOMPASS_SITE", "").rstrip("/")


def fetch(path, *, method="GET", data=None, headers=None):
    request = urllib.request.Request(SITE + path, method=method, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.headers, exc.read()


@unittest.skipUnless(SITE, "Defina GAMECOMPASS_SITE com o endereço do site no ar.")
class SiteServerTests(unittest.TestCase):
    def test_every_screen_address_opens_the_site(self):
        for path in ("/", "/app/conta", "/app/jogos/1091500"):
            status, headers, body = fetch(path)
            self.assertEqual(status, 200, path)
            self.assertIn(b'<div id="root">', body)
            # Sem isto, depois de uma atualização a pessoa continuaria com a versão antiga.
            self.assertEqual(headers["Cache-Control"], "no-cache", path)

    def test_built_files_are_kept_for_a_year_and_compressed(self):
        asset = re.search(rb'/assets/index-[^"]+\.js', fetch("/")[2])[0].decode()
        status, headers, _ = fetch(asset, headers={"Accept-Encoding": "gzip"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "public, max-age=31536000, immutable")
        self.assertEqual(headers["Content-Encoding"], "gzip")
        self.assertIn("javascript", headers["Content-Type"])

    def test_missing_file_is_404_and_is_not_kept(self):
        status, headers, body = fetch("/assets/versao-antiga.js")
        self.assertEqual(status, 404)
        self.assertNotIn(b'<div id="root">', body)
        self.assertIsNone(headers["Cache-Control"])

    def test_security_headers(self):
        for path in ("/", "/assets/versao-antiga.js"):
            _, headers, _ = fetch(path)
            policy = headers["Content-Security-Policy"]
            self.assertIn("default-src 'self'", policy)
            self.assertIn("frame-ancestors 'none'", policy)
            self.assertNotIn("unsafe", policy)
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(headers["Referrer-Policy"], "strict-origin-when-cross-origin")
            self.assertIn("camera=()", headers["Permissions-Policy"])
            self.assertNotRegex(headers["Server"], r"\d", "a versão do servidor não precisa ser anunciada")

    def test_too_many_suggestion_requests_get_a_readable_answer(self):
        # Corpo vazio: com a API no ar ela recusa (422) sem calcular nada; sem a API, o nginx responde 502.
        ask = lambda _: fetch("/api/recommendations", method="POST", data=b"{}", headers={"Content-Type": "application/json"})
        with ThreadPoolExecutor(20) as pool:
            answers = list(pool.map(ask, range(80)))
        limited = [(headers, body) for status, headers, body in answers if status == 429]
        self.assertTrue(limited, "80 pedidos seguidos do mesmo endereço precisam esbarrar no limite")
        self.assertGreaterEqual(len(answers) - len(limited), 20, "o uso normal não pode ser barrado")
        headers, body = limited[0]
        self.assertIn("application/json", headers["Content-Type"])
        self.assertIn("Aguarde", json.loads(body)["detail"])
        self.assertEqual(fetch("/")[0], 200, "o resto do site continua respondendo")


    def test_searches_and_comparisons_have_a_shared_limit(self):
        # Corpo e busca inválidos: a API recusa sem calcular nada e sem consultar a Steam.
        def ask(number):
            if number % 2:
                return fetch("/api/games/search?q=a")
            return fetch("/api/games/1/comparison", method="POST", data=b"[]", headers={"Content-Type": "application/json"})
        with ThreadPoolExecutor(30) as pool:
            answers = list(pool.map(ask, range(400)))
        limited = [body for status, _, body in answers if status == 429]
        self.assertTrue(limited, "400 pedidos seguidos do mesmo endereço precisam esbarrar no limite")
        self.assertGreaterEqual(len(answers) - len(limited), 100, "uma turma abrindo o site junta não pode ser barrada")
        self.assertIn("Aguarde", json.loads(limited[0])["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
