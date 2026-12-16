"""Atualiza no Neo4j os preços dos jogos do catálogo em várias lojas, pela API do IsThereAnyDeal (ITAD).

Grava (:Game)-[:SOLD_AT {preço, desconto, validade, link}]->(:Store). Só lê o catálogo: requisitos, gêneros e notas
não mudam, e o preço não entra na afinidade. O jogo é achado na ITAD pelo código da Steam, nunca pelo nome.

Regras da ITAD seguidas aqui: preços e links ficam como vieram (os links têm a marca de afiliado deles), o site cita
a fonte, e o resultado fica guardado em vez de ser consultado a cada visita.

    docker compose run --rm data python scripts/update_prices.py            # só se a última consulta for antiga
    docker compose run --rm data python scripts/update_prices.py --force    # agora
    python scripts/update_prices.py --every-hours 12                        # serviço prices do Compose
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

API = "https://api.isthereanydeal.com"
COUNTRY, CURRENCY = "BR", "BRL"
STEAM = 61
# Código da loja na ITAD e o nome mostrado no site.
STORES = {STEAM: "Steam", 16: "Epic Games", 35: "GOG", 50: "Nuuvem", 4: "Battle.net"}
LINK_HOSTS = ("itad.link", "isthereanydeal.com")
BATCH = 100
RETRY_SECONDS = 1800

CONSTRAINT = "CREATE CONSTRAINT gamecompass_store_id IF NOT EXISTS FOR (s:Store) REQUIRE s.id IS UNIQUE"
GAMES_QUERY = ("MATCH (g:Game) WHERE g.catalog_format IS NOT NULL"
               " RETURN g.id AS id, g.price AS steam_price, g.prices_checked_at AS checked_at ORDER BY g.id")
WRITE_QUERY = """
UNWIND $rows AS row
MATCH (g:Game {id: row.id})
SET g.itad_id = row.itad_id, g.prices_checked_at = $now, g.price_low = row.low
WITH g, row
OPTIONAL MATCH (g)-[old:SOLD_AT]->(:Store)
WITH g, row, collect(old) AS previous
FOREACH (edge IN previous | DELETE edge)
FOREACH (offer IN row.offers |
    MERGE (s:Store {id: offer.store_id}) SET s.name = offer.store
    CREATE (g)-[r:SOLD_AT]->(s) SET r = offer.props, r.checked_at = $now
)
"""


class PriceError(RuntimeError):
    """Falha ao consultar a ITAD. A mensagem nunca leva a chave."""


def call(path: str, key: str, body, *, opener=urllib.request.urlopen, sleep=time.sleep, attempts: int = 4):
    request = urllib.request.Request(API + path, data=json.dumps(body).encode(), method="POST", headers={
        "ITAD-API-Key": key, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "price-updater/1.0"})
    for attempt in range(1, attempts + 1):
        try:
            with opener(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise PriceError("A ITAD recusou a chave. Confira ITAD_API_KEY no .env.") from None
            if exc.code != 429 and exc.code < 500 or attempt == attempts:
                raise PriceError(f"A ITAD respondeu {exc.code} em {path.split('?')[0]}.") from None
            wait = exc.headers.get("Retry-After", "") if exc.headers else ""
            sleep(min(int(wait), 300) if wait.isdigit() else 5 * attempt)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            if attempt == attempts:
                raise PriceError(f"Não foi possível consultar a ITAD ({type(exc).__name__}).") from None
            sleep(5 * attempt)


def timestamp(value) -> int | None:
    try:
        return int(datetime.fromisoformat(value).timestamp())
    except (TypeError, ValueError):
        return None


def reais(value) -> float | None:
    """Só reais e só valores inteiros em centavos: nada é convertido nem arredondado."""
    if not isinstance(value, dict) or value.get("currency") != CURRENCY:
        return None
    cents = value.get("amountInt")
    return cents / 100 if type(cents) is int and cents >= 0 else None


def offer_from(deal: dict) -> dict | None:
    """Oferta válida, ou None. Um registro incompleto é descartado em vez de virar preço errado."""
    shop = (deal.get("shop") or {}).get("id")
    price, regular = reais(deal.get("price")), reais(deal.get("regular"))
    url = deal.get("url")
    link = urlsplit(url) if isinstance(url, str) else None
    if (shop not in STORES or price is None or deal.get("voucher") or link is None or link.scheme != "https"
            or not any(link.hostname == host or (link.hostname or "").endswith("." + host) for host in LINK_HOSTS)):
        return None
    cut = deal.get("cut")
    props = {"price": price, "regular": regular if regular is not None and regular >= price else price,
             "cut": cut if type(cut) is int and 0 <= cut <= 100 else 0, "url": url,
             "expires_at": timestamp(deal.get("expiry")), "seen_at": timestamp(deal.get("timestamp"))}
    return {"store_id": shop, "store": STORES[shop], "props": {key: value for key, value in props.items() if value is not None}}


def collect(appids: list[str], key: str, request=call) -> list[dict]:
    """Uma linha por jogo, com as ofertas de cada loja. Jogo que a ITAD não conhece fica sem ofertas."""
    rows = []
    for start in range(0, len(appids), BATCH):
        batch = appids[start:start + BATCH]
        found = request(f"/lookup/id/shop/{STEAM}/v1", key, [f"app/{appid}" for appid in batch])
        if not isinstance(found, dict):
            raise PriceError("Resposta inesperada da ITAD na busca dos jogos.")
        ids = {appid: found.get(f"app/{appid}") for appid in batch}
        known = [value for value in ids.values() if value]
        shops = ",".join(str(shop) for shop in STORES)
        prices = request(f"/games/prices/v3?country={COUNTRY}&vouchers=false&shops={shops}", key, known) if known else []
        if not isinstance(prices, list):
            raise PriceError("Resposta inesperada da ITAD nos preços.")
        by_id = {item["id"]: item for item in prices if isinstance(item, dict) and item.get("id")}
        for appid, itad_id in ids.items():
            item = by_id.get(itad_id) or {}
            best = {}
            for offer in filter(None, (offer_from(deal) for deal in item.get("deals") or [])):
                current = best.get(offer["store_id"])
                if current is None or offer["props"]["price"] < current["props"]["price"]:
                    best[offer["store_id"]] = offer
            rows.append({"id": appid, "itad_id": itad_id, "low": reais((item.get("historyLow") or {}).get("all")),
                         "offers": list(best.values())})
    return rows


def drop_false_free(rows: list[dict], steam_prices: dict[str, float | None]) -> None:
    """Tira o "gratuito" da Steam quando a coleta da própria Steam diz que o jogo não é gratuito.

    A ITAD manda preço e preço cheio zero também quando a loja não informa o preço (Path of Exile 2). Promoção de 100%
    tem preço cheio maior que zero e continua valendo, assim como o jogo gratuito só em outra loja (Rocket League).
    """
    for row in rows:
        if steam_prices.get(row["id"]) != 0:
            row["offers"] = [offer for offer in row["offers"]
                             if offer["store_id"] != STEAM or offer["props"]["price"] or offer["props"]["regular"]]


def update(session, key: str, now: int, max_age: int, request=call) -> dict:
    games = session.run(GAMES_QUERY).data()
    if not games:
        raise PriceError("O catálogo ainda não foi carregado no Neo4j.")
    oldest = min(row["checked_at"] or 0 for row in games)
    if max_age and now - oldest < max_age:
        # next_in: depois de um reinício, o serviço espera só o que falta, e não o período inteiro de novo.
        return {"status": "ok", "action": "preços já estavam em dia", "games": len(games), "next_in": max_age - (now - oldest)}
    rows = collect([row["id"] for row in games], key, request)
    drop_false_free(rows, {row["id"]: row.get("steam_price") for row in games})
    if not any(row["offers"] for row in rows):
        # Tudo vazio é falha da fonte, não fim das vendas: os preços anteriores ficam.
        raise PriceError("A ITAD não devolveu nenhum preço; os anteriores foram mantidos.")
    session.run(CONSTRAINT).consume()
    session.execute_write(lambda tx: tx.run(WRITE_QUERY, rows=rows, now=now).consume())
    stores = {}
    for row in rows:
        for offer in row["offers"]:
            stores[offer["store"]] = stores.get(offer["store"], 0) + 1
    return {"status": "ok", "action": "preços atualizados", "games": len(rows),
            "without_offers": sum(not row["offers"] for row in rows), "offers": stores}


def run_once(key: str, max_age: int) -> dict:
    password = os.getenv("NEO4J_PASSWORD", "")
    if not password:
        raise PriceError("Defina NEO4J_PASSWORD no ambiente.")
    with GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                              auth=(os.getenv("NEO4J_USER", "neo4j"), password), connection_timeout=10,
                              notifications_min_severity="OFF") as driver:
        with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
            return update(session, key, int(time.time()), max_age)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true", help="Consulta mesmo que os preços sejam recentes.")
    parser.add_argument("--every-hours", type=float, default=0, help="Fica rodando e repete a cada N horas.")
    args = parser.parse_args(argv)
    key = os.getenv("ITAD_API_KEY", "").strip()
    if not key:
        # Sem chave o site continua funcionando com o preço da Steam que veio no catálogo.
        print(json.dumps({"status": "ok", "action": "sem ITAD_API_KEY: preços de outras lojas desligados"}, ensure_ascii=False), flush=True)
        return 0
    period = int(args.every_hours * 3600)
    while True:
        wait = period
        try:
            report = run_once(key, 0 if args.force else period or 12 * 3600)
            print(json.dumps(report, ensure_ascii=False), flush=True)
            wait = report.get("next_in", period)
        except (PriceError, OSError, DriverError, Neo4jError) as exc:
            print(f"Erro ao atualizar os preços ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)
            if not period:
                return 1
            wait = min(RETRY_SECONDS, period)
        if not period:
            return 0
        time.sleep(wait)


if __name__ == "__main__":
    raise SystemExit(main())
