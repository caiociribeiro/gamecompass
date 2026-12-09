"""Backup das contas do Neo4j: exporta e restaura usuários e interações num arquivo JSON.

O catálogo (jogos, CPUs, GPUs) não entra: ele é refeito a partir dos arquivos versionados
pelo serviço catalog. Sessões e tentativas de login também ficam de fora, porque expiram;
depois de restaurar, cada pessoa só precisa entrar de novo.

O arquivo tem e-mails e hashes de senha: fica em data/backups/, fora do Git, legível só pelo dono.

    docker compose run --rm data python scripts/backup_accounts.py export
    docker compose run --rm data python scripts/backup_accounts.py restore --input data/backups/<arquivo>.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "data" / "backups"
FORMAT = "gamecompass-accounts-v1"
# As mesmas restrições que a API cria; restaurar num banco novo não pode duplicar contas.
SCHEMA = (
    "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE",
    "CREATE CONSTRAINT user_email IF NOT EXISTS FOR (u:User) REQUIRE u.email IS UNIQUE",
)
EXPORT_QUERY = (
    "MATCH (u:User) OPTIONAL MATCH (u)-[r:INTERACTED]->(g:Game)"
    " WITH u, collect(CASE WHEN g IS NULL THEN NULL ELSE r {.*, game_id: g.id} END) AS interactions"
    " RETURN u {.*} AS user, interactions ORDER BY u.created_at, u.id"
)
RESTORE_USER = "MERGE (u:User {id: $user.id}) SET u = $user"
RESTORE_INTERACTIONS = (
    "MATCH (u:User {id: $uid}) UNWIND $rows AS row"
    " MATCH (g:Game {id: row.game_id})"
    " MERGE (u)-[r:INTERACTED]->(g) SET r = row.props"
    " RETURN count(r) AS restored"
)


def export_accounts(session, now: int) -> dict:
    users = []
    for row in session.run(EXPORT_QUERY).data():
        user = dict(row["user"])
        user["interactions"] = sorted((dict(item) for item in row["interactions"] if item), key=lambda item: item["game_id"])
        users.append(user)
    return {"format": FORMAT, "exported_at": now, "users": users,
            "interactions": sum(len(user["interactions"]) for user in users)}


def restore_accounts(session, backup: dict) -> dict:
    if backup.get("format") != FORMAT:
        raise ValueError(f"Formato desconhecido: {backup.get('format')!r} (esperado {FORMAT}).")
    for query in SCHEMA:
        session.run(query).consume()
    users = restored = skipped = 0
    for entry in backup["users"]:
        user = {key: value for key, value in entry.items() if key != "interactions"}
        if not user.get("id") or not user.get("email"):
            raise ValueError("Conta sem id ou e-mail no arquivo; nada foi restaurado depois dela.")
        session.run(RESTORE_USER, user=user).consume()
        users += 1
        rows = [{"game_id": item["game_id"], "props": {k: v for k, v in item.items() if k != "game_id"}}
                for item in entry.get("interactions", [])]
        if rows:
            done = session.run(RESTORE_INTERACTIONS, uid=user["id"], rows=rows).single()["restored"]
            restored += done
            skipped += len(rows) - done
    # Interação com jogo que saiu do catálogo não tem onde se ligar: fica contada como pulada.
    return {"users": users, "interactions": restored, "skipped_interactions": skipped}


def write_backup(backup: dict, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    # Criado já com permissão só do dono: o arquivo tem e-mails e hashes de senha.
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(backup, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write("\n")
    give_to_folder_owner(output)
    return output


def give_to_folder_owner(output: Path) -> None:
    """No contêiner o script roda como root; o arquivo passa a ser de quem é dono da pasta acima de backups/.

    Sem isso, quem rodou pelo Compose não conseguiria ler nem apagar o próprio backup fora do contêiner.
    """
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    owner = output.parent.parent.stat()
    for path in (output.parent, output):
        os.chown(path, owner.st_uid, owner.st_gid)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Grava as contas num arquivo novo em data/backups/.")
    export.add_argument("--output", type=Path, help="Caminho do arquivo (padrão: data/backups/contas-<data>.json).")
    restore = commands.add_parser("restore", help="Recria as contas e interações a partir de um arquivo.")
    restore.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        password = os.getenv("NEO4J_PASSWORD", "")
        if not password:
            raise ValueError("Defina NEO4J_PASSWORD no ambiente.")
        backup = json.loads(args.input.read_text(encoding="utf-8")) if args.command == "restore" else None
        with GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.getenv("NEO4J_USER", "neo4j"), password), connection_timeout=10,
                                  notifications_min_severity="OFF") as driver:
            driver.verify_connectivity()
            with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
                if args.command == "export":
                    now = int(time.time())
                    data = export_accounts(session, now)
                    path = write_backup(data, args.output or BACKUPS / time.strftime("contas-%Y%m%d-%H%M%S.json", time.gmtime(now)))
                    report = {"status": "ok", "action": "export", "file": str(path),
                              "users": len(data["users"]), "interactions": data["interactions"]}
                else:
                    report = {"status": "ok", "action": "restore", **restore_accounts(session, backup)}
        print(json.dumps(report, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, KeyError, DriverError, Neo4jError) as exc:
        print(f"Erro no backup das contas ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
