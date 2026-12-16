"""Carrega Game, Genre, Tag, Studio e as peças que cada jogo pede; preserva os demais nós e relações do banco."""

import argparse
import csv
import json
import os
import re
from pathlib import Path
import sys

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

from game_catalog import FORMAT, FIELDS, OWNER, ROOT, hardware_rows, sha256, validate_catalog

CONSTRAINTS = (
    "CREATE CONSTRAINT gamecompass_game_id IF NOT EXISTS FOR (g:Game) REQUIRE g.id IS UNIQUE",
    "CREATE CONSTRAINT gamecompass_genre_name IF NOT EXISTS FOR (g:Genre) REQUIRE g.name IS UNIQUE",
    "CREATE CONSTRAINT gamecompass_tag_name IF NOT EXISTS FOR (t:Tag) REQUIRE t.name IS UNIQUE",
    "CREATE CONSTRAINT gamecompass_studio_id IF NOT EXISTS FOR (s:Studio) REQUIRE s.id IS UNIQUE",
)
# Aumente ao mudar os nós ou as relações gravados aqui: o serviço catalog recarrega os bancos com versão anterior.
GRAPH_VERSION = 2
# Partes do nome que vêm depois de vírgula mas não são outro estúdio: "FromSoftware, Inc.".
COMPANY_SUFFIX = re.compile(r"(?:ltd|inc|llc|co|corp|gmbh|s\.a|s\.?r\.?l)\.?", re.I)
PORT_NOTE = re.compile(r"\s*\((?:mac|macos|linux|windows)\)$", re.I)
HARDWARE_QUERIES = {
    kind: f"""UNWIND $rows AS row
        OPTIONAL MATCH (h:{kind} {{name: row.name}})
        RETURN row.name AS expected, h.name AS name, h.performance_score AS performance_score,
               h.score_version AS score_version"""
    for kind in ("CPU", "GPU")
}
WRITE_QUERY = """
UNWIND $rows AS row
MERGE (g:Game {id: row.id})
SET g += row.properties
WITH g, row
OPTIONAL MATCH (g)-[old:HAS_GENRE|HAS_TAG|MADE_BY|REQUIRES]->()
WHERE old.source = $owner
WITH g, row, collect(old) AS previous
FOREACH (edge IN previous | DELETE edge)
FOREACH (name IN row.genres |
    MERGE (genre:Genre {name: name})
    MERGE (g)-[:HAS_GENRE {source: $owner}]->(genre)
)
FOREACH (name IN row.tags |
    MERGE (tag:Tag {name: name})
    MERGE (g)-[:HAS_TAG {source: $owner}]->(tag)
)
FOREACH (item IN row.studios |
    MERGE (studio:Studio {id: item.id}) SET studio.name = item.name
    MERGE (g)-[made:MADE_BY {source: $owner}]->(studio) SET made.lead = item.lead
)
"""
# As peças já existem (são conferidas antes); MATCH em vez de MERGE, para nunca criar peça sem nota.
REQUIRES_QUERIES = {
    kind: f"""UNWIND $rows AS row
        MATCH (g:Game {{id: row.game}})
        MATCH (h:{kind} {{name: row.part}})
        CREATE (g)-[:REQUIRES {{source: $owner, platform: row.platform, level: row.level}}]->(h)"""
    for kind in ("CPU", "GPU")
}
ORPHAN_STUDIOS = "MATCH (s:Studio) WHERE NOT (s)<-[:MADE_BY]-() DELETE s"


def split_studios(text: str | None) -> list[dict]:
    """Separa o texto da Steam em estúdios. O primeiro é o principal (lead); os demais costumam ser apoio ou versões
    de outros sistemas, e sozinhos não bastam para dizer que dois jogos são do mesmo estúdio."""
    names: list[str] = []
    for part in (text or "").split(","):
        part = part.strip()
        if names and COMPANY_SUFFIX.fullmatch(part):
            names[-1] += f", {part}"
        elif part:
            names.append(part)
    studios: dict[str, dict] = {}
    for name in names:
        name = PORT_NOTE.sub("", name)
        studios.setdefault(name.casefold(), {"id": name.casefold(), "name": name, "lead": not studios})
    return list(studios.values())


def required_parts(game: dict) -> list[dict]:
    """Peças reconhecidas em cada requisito. São alternativas ("esta ou aquela"), e não uma lista do que é preciso ter."""
    rows = []
    for platform, target in game["platforms"].items():
        for level in ("minimum", "recommended"):
            hardware = ((target or {}).get(level) or {}).get("hardware") or {}
            for kind in REQUIRES_QUERIES:
                names = {item["name"] for item in (hardware.get(kind) or {}).get("alternatives") or []
                         if item["status"] == "matched"}
                rows += [{"game": game["id"], "kind": kind, "part": name, "platform": platform, "level": level}
                         for name in sorted(names)]
    return rows


def prepare_payload(data: dict) -> list[dict]:
    validate_catalog(data)
    rows = []
    # O mesmo estúdio aparece como "CREATIVE ASSEMBLY" e "Creative Assembly": fica um nome só, sem ser todo maiúsculo.
    names: dict[str, str] = {}
    for studio in (item for game in data["games"] for item in split_studios(game.get("developer"))):
        if studio["id"] not in names or names[studio["id"]].isupper():
            names[studio["id"]] = studio["name"]
    for game in data["games"]:
        properties = {key: game[key] for key in ("title", "price", *FIELDS)}
        properties.update(catalog_format=FORMAT, graph_version=GRAPH_VERSION, score_version=data["score_version"],
            hardware_sha256=data["hardware_sha256"], catalog_sha256=data["catalog_sha256"],
            aliases_sha256=data["aliases_sha256"], selection_sha256=data["selection_sha256"],
            curation_sha256=data.get("curation_sha256"),
            source_url=game["source"]["source_url"], collected_at=game["source"]["collected_at"],
            catalog_json=json.dumps(game, ensure_ascii=False, allow_nan=False))
        rows.append({"id": game["id"], "properties": properties, "genres": game["genres"], "tags": game["themes"],
            "studios": [{**studio, "name": names[studio["id"]]} for studio in split_studios(game.get("developer"))],
            "requires": required_parts(game)})
    return rows


def create_constraints(tx):
    for query in CONSTRAINTS:
        tx.run(query).consume()


def write_games(tx, data: dict, rows: list[dict]) -> dict:
    # A carga não utiliza uma pontuação CSV divergente do catálogo da aplicação.
    for kind in ("CPU", "GPU"):
        expected = {row["name"]: row for row in data["hardware"] if row["component_type"] == kind}
        found = tx.run(HARDWARE_QUERIES[kind], rows=list(expected.values())).data()
        if len(found) != len(expected) or any(
            row["name"] != row["expected"]
            or row["score_version"] != expected[row["expected"]]["score_version"]
            or row["performance_score"] != expected[row["expected"]]["performance_score"]
            for row in found
        ):
            raise ValueError("Carregue no Neo4j o mesmo catálogo manual usado no processamento dos jogos.")
    summary = tx.run(WRITE_QUERY, rows=rows, owner=OWNER).consume()
    created = summary.counters.relationships_created
    for kind, query in REQUIRES_QUERIES.items():
        parts = [item for row in rows for item in row["requires"] if item["kind"] == kind]
        done = tx.run(query, rows=parts, owner=OWNER).consume().counters.relationships_created
        if done != len(parts):
            raise ValueError(f"Requisitos citam {kind} que não está no Neo4j ({len(parts) - done} sem ligação).")
        created += done
    tx.run(ORPHAN_STUDIOS).consume()
    return {"nodes_created": summary.counters.nodes_created, "relationships_created": created}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/catalog/games_manual_v1.json")
    parser.add_argument("--catalog", type=Path, default=ROOT / "data/catalog/hardware_manual_v1.csv")
    parser.add_argument("--aliases", type=Path, default=ROOT / "data/catalog/hardware_aliases.json")
    parser.add_argument("--curation", type=Path, default=ROOT / "data/catalog/requirements_curation.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        rows = prepare_payload(data)
        if data["catalog_sha256"] != sha256(args.catalog) or data["aliases_sha256"] != sha256(args.aliases):
            raise ValueError("Catálogo ou aliases mudaram. Reprocesse os jogos antes da carga. Se você não editou "
                             "esses arquivos, o Git pode ter trocado as quebras de linha no checkout (comum no "
                             "Windows): atualize o repositório (.gitattributes) e baixe data/catalog de novo.")
        if data.get("curation_sha256") is not None and data["curation_sha256"] != sha256(args.curation):
            raise ValueError("A curadoria mudou. Reprocesse os jogos antes da carga (ou, sem edição, confira as "
                             "quebras de linha do checkout).")
        if data["hardware"] != hardware_rows(args.catalog):
            raise ValueError("Referência de hardware divergente do CSV.")
        report = {"status": "ok", "dry_run": args.dry_run, "games": len(rows),
            "genres": len({name for row in rows for name in row["genres"]}),
            "tags": len({name for row in rows for name in row["tags"]}),
            "studios": len({studio["id"] for row in rows for studio in row["studios"]}),
            "requirements": sum(len(row["requires"]) for row in rows),
            "needs_review": sum(game["status"] == "needs_review" for game in data["games"])}
        if args.dry_run:
            print(json.dumps(report, ensure_ascii=False))
            return 0
        password = os.getenv("NEO4J_PASSWORD", "")
        if not password:
            raise ValueError("Defina NEO4J_PASSWORD no ambiente.")
        with GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            auth=(os.getenv("NEO4J_USER", "neo4j"), password), connection_timeout=10,
            connection_acquisition_timeout=15, max_transaction_retry_time=10) as driver:
            driver.verify_connectivity()
            database = os.getenv("NEO4J_DATABASE", "neo4j")
            with driver.session(database=database) as session:
                session.execute_write(create_constraints)
                counts = session.execute_write(write_games, data, rows)
        report.update(database=database, **counts)
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (OSError, ValueError, UnicodeError, csv.Error, DriverError, Neo4jError) as exc:
        print(f"Erro na carga de jogos ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
