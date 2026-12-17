"""Apaga o que passou do prazo prometido na política de privacidade.

1. Contas sem login há dois anos, com tudo o que é delas (sessões, interações e histórico de sugestões).
2. Sessões, contagens de tentativas e marcas de contas excluídas que já venceram.

Conta sem nenhuma data conhecida nunca é apagada. Os jogos do catálogo não mudam.

    docker compose run --rm data python scripts/purge_old_data.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

DAY = 86400
# O mesmo prazo está escrito em frontend/src/pages/Privacy.tsx: mude os dois juntos.
ACCOUNT_DAYS = 730
RETRY_SECONDS = 600

# A sessão dura 7 dias, então quem usa a conta sempre tem um login recente.
# Contas criadas antes de o login ser anotado contam pela última edição do perfil ou pela criação.
IDLE = "MATCH (u:User) WHERE coalesce(u.last_login_at, u.profile_updated_at, u.created_at) < $limit"
EXPIRED = {
    "sessions": "MATCH (n:Session) WHERE n.expires_at <= $now",
    "attempts": "MATCH (n:LoginAttempt) WHERE coalesce(n.expires_at, n.updated_at) <= $now",
    # Marca de conta excluída (ver backup_accounts.py). Num backup mais velho que isto, a conta já volta parada e sai no item 1.
    "deletion_marks": "MATCH (n:DeletedAccount) WHERE n.deleted_at < $limit",
}
OWNED = " OPTIONAL MATCH (u)-[:HAS_SESSION|SUGGESTED]->(owned) WHERE owned:Session OR owned:SuggestionRun DETACH DELETE owned"


def purge(runner, now: int, dry_run: bool = False) -> dict:
    """`runner` é uma sessão ou transação do Neo4j. Devolve só contagens, sem nenhum dado das contas."""
    limit = now - ACCOUNT_DAYS * DAY
    report = {"accounts": runner.run(IDLE + " RETURN count(u) AS n", limit=limit).single()["n"]}
    if not dry_run:
        runner.run(IDLE + OWNED, limit=limit).consume()
        runner.run(IDLE + " DETACH DELETE u", limit=limit).consume()
    for name, match in EXPIRED.items():
        report[name] = runner.run(match + " RETURN count(n) AS n", now=now, limit=limit).single()["n"]
        if not dry_run:
            runner.run(match + " DETACH DELETE n", now=now, limit=limit).consume()
    return report


def run_once(password: str, dry_run: bool) -> dict:
    with GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                              auth=(os.getenv("NEO4J_USER", "neo4j"), password), connection_timeout=10,
                              notifications_min_severity="OFF") as driver:
        with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
            return session.execute_write(purge, int(time.time()), dry_run)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="Só conta o que seria apagado.")
    parser.add_argument("--every-hours", type=float, default=0, help="Fica rodando e repete a cada N horas.")
    args = parser.parse_args(argv)
    password = os.getenv("NEO4J_PASSWORD", "")
    if not password:
        print("Defina NEO4J_PASSWORD no ambiente.", file=sys.stderr)
        return 1
    period = args.every_hours * 3600
    while True:
        wait = period
        try:
            print(json.dumps({"status": "ok", "dry_run": args.dry_run, **run_once(password, args.dry_run)}), flush=True)
        except (OSError, DriverError, Neo4jError) as exc:
            print(f"Erro na limpeza de dados vencidos ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)
            if not period:
                return 1
            wait = min(RETRY_SECONDS, period)
        if not period:
            return 0
        time.sleep(wait)


if __name__ == "__main__":
    raise SystemExit(main())
