"""Lê o catálogo Game/Genre/Tag e reavalia requisitos com o hardware atual."""

import json
import re
import unicodedata

from .hardware import requirements_block

# As características das âncoras são lidas uma vez só, e cada candidato compara as suas com essa lista.
# Cruzar cada candidato com cada âncora pelo grafo (a versão anterior) custava 4 vezes mais com 250 jogos.
QUERY = """
OPTIONAL MATCH (a:Game)-[:HAS_GENRE|HAS_TAG]->(facet)
WHERE a.id IN $anchors
WITH collect(DISTINCT facet.name) AS wanted
MATCH (c:Game)
WHERE c.catalog_format = $format AND (size($ids) = 0 OR c.id IN $ids)
  AND NOT c.id IN $excluded
WITH c, wanted, [(c)-[:HAS_GENRE]->(genre:Genre) | genre.name] AS genres,
     [(c)-[:HAS_TAG]->(tag:Tag) | tag.name] AS tags
WITH c, genres, tags, [name IN genres + tags WHERE name IN wanted] AS shared
WHERE NOT $related OR size(shared) > 0
   OR any(name IN genres WHERE name IN $genres)
   OR any(name IN tags WHERE name IN $tags)
RETURN c.id AS id, c.catalog_json AS catalog_json, genres, tags, shared
ORDER BY size(shared) DESC, c.title, c.id
LIMIT $limit
"""


def read_graph_games(driver, database, *, ids=(), anchors=(), genres=(), tags=(), related=False):
    with driver.session(database=database, default_access_mode="READ") as session:
        rows = session.execute_read(lambda tx: tx.run(QUERY, format="steam_games_v1", ids=list(ids),
            excluded=list(anchors) if related else [], anchors=list(anchors), genres=list(genres),
            tags=list(tags), related=related, limit=250).data())
    result = []
    for row in rows:
        raw = row.get("catalog_json")
        if not isinstance(raw, str):
            continue
        game = json.loads(raw)
        if (not isinstance(game, dict) or game.get("id") != row.get("id")
            or not isinstance(game.get("title"), str) or not isinstance(game.get("platforms"), dict)):
            raise ValueError("Registro de jogo inválido no Neo4j.")
        game["genres"] = row["genres"]
        game["themes"] = row["tags"]
        game["themes_status"] = "classified"
        game["catalog_source"] = "neo4j"
        game["shared_facets"] = row["shared"]
        result.append(game)
    return result


TITLES = "MATCH (c:Game) WHERE c.catalog_format = $format RETURN c.id AS id, c.title AS title"


def fold(text):
    """Minúsculas, sem acentos e sem pontuação: "The Witcher® 3:" -> "the witcher 3"."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.casefold()).split())


def search_graph_titles(driver, database, query, *, limit=20):
    """Jogos do catálogo cujo título contém todas as palavras da busca; começa-com vem primeiro."""
    words = fold(query).split()
    if not words:
        return []
    with driver.session(database=database, default_access_mode="READ") as session:
        rows = session.execute_read(lambda tx: tx.run(TITLES, format="steam_games_v1").data())
    found = []
    for row in rows:
        title = row.get("title")
        if not isinstance(title, str) or not isinstance(row.get("id"), str):
            continue
        folded = fold(title)
        title_words = folded.split()
        if all(any(word in part for part in title_words) for word in words):
            found.append((not folded.startswith(" ".join(words)), folded, row["id"], title))
    return [{"id": appid, "title": title} for _, _, appid, title in sorted(found)[:limit]]


SIMILAR = """
MATCH (g:Game {id: $id}) WHERE g.catalog_format = $format
OPTIONAL MATCH (g)-[:HAS_GENRE|HAS_TAG]->(facet)
WITH g, collect(DISTINCT facet) AS facets
UNWIND facets AS facet
MATCH (facet)<-[:HAS_GENRE|HAS_TAG]-(c:Game)
WHERE c.catalog_format = $format AND c.id <> g.id AND NOT c.id IN $hidden
WITH g, facets, c, collect(DISTINCT facet) AS shared
OPTIONAL MATCH (c)-[:HAS_GENRE|HAS_TAG]->(own)
WITH g, facets, c, shared, count(DISTINCT own) AS theirs
RETURN c.id AS id, [f IN shared WHERE f:Genre | f.name] AS shared_genres,
       [f IN shared WHERE f:Tag | f.name] AS shared_tags, size(facets) AS mine, theirs,
       EXISTS { MATCH (g)-[a:MADE_BY]->(:Studio)<-[b:MADE_BY]-(c) WHERE a.lead OR b.lead } AS same_studio
"""
STUDIO_BONUS = 0.1
SIMILAR_POOL = 12


def similar_games(driver, database, appid, *, hidden=(), limit=6):
    """Jogos do catálogo parecidos com `appid`: Jaccard de gêneros e temáticas, com bônus pequeno para o mesmo estúdio.

    Mesmo estúdio é dividir um nó Studio que seja o principal de pelo menos um dos dois jogos.

    É uma lista de navegação, separada do motor rules_v1; não altera afinidade nem requisitos.
    """
    with driver.session(database=database, default_access_mode="READ") as session:
        rows = session.execute_read(lambda tx: tx.run(SIMILAR, id=appid, format="steam_games_v1",
            hidden=list(hidden)).data())
    scored = []
    for row in rows:
        shared = len(row["shared_genres"]) + len(row["shared_tags"])
        union = row["mine"] + row["theirs"] - shared
        if shared and union > 0:
            scored.append((shared / union, bool(row["same_studio"]), row))
    scored.sort(key=lambda item: (-(item[0] + STUDIO_BONUS * item[1]), item[2]["id"]))
    pool = scored[:SIMILAR_POOL]
    if not pool:
        return []
    games = {game["id"]: game for game in read_graph_games(driver, database,
        ids=[row["id"] for *_, row in pool])}
    result = []
    for jaccard, same, row in pool:
        game = games.get(row["id"])
        if not game:
            continue
        result.append((-(jaccard + STUDIO_BONUS * same), game["title"], game["id"], {
            "id": game["id"], "title": game["title"], "image_url": game.get("image_url"),
            "developer": game.get("developer"), "year": game.get("year"), "age_rating": game.get("age_rating"),
            "shared_genres": row["shared_genres"], "shared_themes": row["shared_tags"],
            "same_developer": same, "similarity": round(jaccard * 100)}))
    result.sort(key=lambda item: item[:3])
    return [item for *_, item in result[:limit]]


def refresh_requirements(game, context):
    """O texto preservado evita servir notas de hardware antigas do snapshot."""
    for name, platform in game["platforms"].items():
        for level in ("minimum", "recommended"):
            block = platform.get(level)
            if isinstance(block, dict):
                platform[level] = requirements_block(block.get("text"), context,
                    appid=game["id"], platform=name, level=level)
    for level, prefix in (("minimum", "min"), ("recommended", "rec")):
        block = game["platforms"].get("Windows", {}).get(level)
        requirements = block["requirements"] if block else {}
        game.update({f"{prefix}_{field}": requirements.get(field) for field in ("ram_gb", "cpu_score", "gpu_score")})
    game["hardware_source"] = {key: context[key] for key in ("catalog_sha256", "aliases_sha256", "hardware_sha256", "curation_sha256")} if context else None
    return game
