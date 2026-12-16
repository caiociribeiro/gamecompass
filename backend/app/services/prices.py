"""Preços em várias lojas, gravados no grafo por scripts/update_prices.py: (:Game)-[:SOLD_AT]->(:Store).

Só leitura e só informação: o preço não entra na afinidade nem na comparação de requisitos.
"""

MAX_AGE = 3 * 86400  # consulta mais velha que isso não é mostrada como preço atual
SOURCE = {"name": "IsThereAnyDeal", "url": "https://isthereanydeal.com/"}

QUERY = """
MATCH (g:Game)-[r:SOLD_AT]->(s:Store)
WHERE (size($ids) = 0 OR g.id IN $ids) AND r.checked_at >= $fresh
  AND (r.expires_at IS NULL OR r.expires_at > $now)
RETURN g.id AS id, g.price_low AS low, s.name AS store, r {.*} AS offer
"""


def read_prices(driver, database, now: int, ids=()) -> dict[str, dict]:
    """Ofertas válidas por jogo, da mais barata à mais cara. Oferta vencida ou consulta antiga fica de fora."""
    with driver.session(database=database, default_access_mode="READ") as session:
        rows = session.execute_read(lambda tx: tx.run(QUERY, ids=list(ids), now=now, fresh=now - MAX_AGE).data())
    games: dict[str, dict] = {}
    for row in rows:
        offer = row["offer"]
        game = games.setdefault(row["id"], {"offers": [], "lowest_ever": row["low"], "checked_at": offer["checked_at"]})
        game["offers"].append({"store": row["store"], "price": offer["price"], "regular": offer["regular"], "cut": offer["cut"],
                               "url": offer["url"], "expires_at": offer.get("expires_at")})
    for game in games.values():
        game["offers"].sort(key=lambda offer: (offer["price"], offer["store"]))
    return games


def best_offers(games: dict[str, dict]) -> dict[str, dict]:
    """Só a oferta mais barata de cada jogo, sem o link: é o que os cards e os filtros usam."""
    return {gid: {**{key: game["offers"][0][key] for key in ("store", "price", "regular", "cut")}, "stores": len(game["offers"])}
            for gid, game in games.items()}
