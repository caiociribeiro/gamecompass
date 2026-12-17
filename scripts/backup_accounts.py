"""Backup das contas do Neo4j: exporta e restaura usuários, interações e histórico de sugestões num arquivo JSON.

O catálogo (jogos, CPUs, GPUs) não entra: ele é refeito a partir dos arquivos versionados
pelo serviço catalog. Sessões e tentativas de login também ficam de fora, porque expiram;
depois de restaurar, cada pessoa só precisa entrar de novo.

Conta excluída não volta: a exclusão deixa no banco só o código aleatório da conta (:DeletedAccount), que vai
junto em todo backup. A restauração pula esses códigos, os do banco e os de todos os backups da mesma pasta.

O arquivo tem e-mails e hashes de senha: fica em data/backups/, fora do Git, legível só pelo dono.

O serviço `backup` do Compose faz uma cópia por dia (comando auto) e apaga as que têm mais de 30 dias.

    docker compose run --rm data python scripts/backup_accounts.py export
    docker compose run --rm data python scripts/backup_accounts.py restore --input data/backups/<arquivo>.json
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import re
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "data" / "backups"
FORMAT = "gamecompass-accounts-v1"
DAY = 86400
# O mesmo prazo está escrito em frontend/src/pages/Privacy.tsx: mude os dois juntos.
KEEP_DAYS = 30
RETRY_SECONDS = 600
NAME = "contas-%Y%m%d-%H%M%S.json"
# As mesmas restrições que a API cria; restaurar num banco novo não pode duplicar contas.
SCHEMA = (
    "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE",
    "CREATE CONSTRAINT user_email IF NOT EXISTS FOR (u:User) REQUIRE u.email IS UNIQUE",
    "CREATE CONSTRAINT deleted_account_id IF NOT EXISTS FOR (d:DeletedAccount) REQUIRE d.id IS UNIQUE",
)
EXPORT_QUERY = (
    "MATCH (u:User) OPTIONAL MATCH (u)-[r:INTERACTED]->(g:Game)"
    " WITH u, collect(CASE WHEN g IS NULL THEN NULL ELSE r {.*, game_id: g.id} END) AS interactions"
    " RETURN u {.*} AS user, interactions, [(u)-[:SUGGESTED]->(s:SuggestionRun) | s {.*}] AS suggestions"
    " ORDER BY u.created_at, u.id"
)
DELETED_QUERY = "MATCH (d:DeletedAccount) RETURN d.id AS id, d.deleted_at AS deleted_at ORDER BY d.id"
RESTORE_DELETED = "UNWIND $rows AS row MERGE (d:DeletedAccount {id: row.id}) ON CREATE SET d.deleted_at = row.deleted_at"
# Não devolve linha se o e-mail já é de outra conta (trocado ou cadastrado depois do backup).
RESTORE_USER = (
    "OPTIONAL MATCH (other:User {email: $user.email}) WHERE other.id <> $user.id"
    " WITH other WHERE other IS NULL"
    " MERGE (u:User {id: $user.id}) SET u = $user RETURN u.id AS id"
)
RESTORE_INTERACTIONS = (
    "MATCH (u:User {id: $uid}) UNWIND $rows AS row"
    " MATCH (g:Game {id: row.game_id})"
    " MERGE (u)-[r:INTERACTED]->(g) SET r = row.props"
    " RETURN count(r) AS restored"
)

RESTORE_SUGGESTIONS = (
    "MATCH (u:User {id: $uid}) UNWIND $rows AS row MERGE (u)-[:SUGGESTED]->(s:SuggestionRun {id: row.id}) SET s = row"
)


def export_accounts(session, now: int) -> dict:
    users = []
    for row in session.run(EXPORT_QUERY).data():
        user = dict(row["user"])
        user["interactions"] = sorted((dict(item) for item in row["interactions"] if item), key=lambda item: item["game_id"])
        user["suggestions"] = sorted((dict(item) for item in row["suggestions"]), key=lambda item: (item["created_at"], item["id"]))
        users.append(user)
    return {"format": FORMAT, "exported_at": now, "users": users,
            "deleted": [dict(row) for row in session.run(DELETED_QUERY).data()],
            "interactions": sum(len(user["interactions"]) for user in users)}


def deletions_beside(path: Path) -> list[dict]:
    """Contas excluídas anotadas nos outros backups da pasta: um backup mais novo sabe de exclusões que o antigo não sabe."""
    found = {}
    for other in sorted(path.parent.glob("contas-*.json")):
        try:
            rows = json.loads(other.read_text(encoding="utf-8")).get("deleted") or []
            found.update({row["id"]: row for row in rows})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"Aviso: {other.name} não pôde ser lido ({type(exc).__name__}); exclusões anotadas nele foram ignoradas.", file=sys.stderr)
    return list(found.values())


def restore_accounts(session, backup: dict, known_deletions: list[dict] = ()) -> dict:
    if backup.get("format") != FORMAT:
        raise ValueError(f"Formato desconhecido: {backup.get('format')!r} (esperado {FORMAT}).")
    for query in SCHEMA:
        session.run(query).consume()
    deletions = [*(backup.get("deleted") or []), *known_deletions]
    session.run(RESTORE_DELETED, rows=deletions).consume()
    deleted = {row["id"] for row in session.run(DELETED_QUERY).data()}
    users = restored = skipped = skipped_deleted = skipped_emails = 0
    for entry in backup["users"]:
        user = {key: value for key, value in entry.items() if key not in ("interactions", "suggestions")}
        if not user.get("id") or not user.get("email"):
            raise ValueError("Conta sem id ou e-mail no arquivo; nada foi restaurado depois dela.")
        if user["id"] in deleted:
            skipped_deleted += 1
            continue
        if not session.run(RESTORE_USER, user=user).data():
            skipped_emails += 1
            continue
        users += 1
        # Backups feitos até 17/12/2026 não têm o histórico.
        if entry.get("suggestions"):
            session.run(RESTORE_SUGGESTIONS, uid=user["id"], rows=entry["suggestions"]).consume()
        rows = [{"game_id": item["game_id"], "props": {k: v for k, v in item.items() if k != "game_id"}}
                for item in entry.get("interactions", [])]
        if rows:
            done = session.run(RESTORE_INTERACTIONS, uid=user["id"], rows=rows).single()["restored"]
            restored += done
            skipped += len(rows) - done
    # Interação com jogo que saiu do catálogo não tem onde se ligar: fica contada como pulada.
    return {"users": users, "interactions": restored, "skipped_interactions": skipped,
            "skipped_deleted": skipped_deleted, "skipped_emails": skipped_emails}


def write_backup(backup: dict, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"{output} já existe.")
    # Escrito com outro nome e renomeado no fim: uma cópia pela metade nunca passa por backup bom.
    partial = output.with_name(output.name + ".parcial")
    partial.unlink(missing_ok=True)
    # Criado já com permissão só do dono: o arquivo tem e-mails e hashes de senha.
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(backup, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write("\n")
    os.replace(partial, output)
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


def backup_name(moment: int) -> str:
    return time.strftime(NAME, time.gmtime(moment))


def made_at(path: Path) -> int | None:
    """Data que está no nome. None para qualquer outro arquivo da pasta, que a limpeza não pode tocar."""
    if not re.fullmatch(r"contas-\d{8}-\d{6}\.json", path.name):
        return None
    try:
        return calendar.timegm(time.strptime(path.name, NAME))
    except ValueError:
        return None


def automatic(session, folder: Path, now: int, every: int = DAY) -> dict:
    """Um backup por período. As cópias vencidas só saem depois de a nova estar gravada."""
    copies = {path: made_at(path) for path in folder.glob("contas-*.json")} if folder.exists() else {}
    copies = {path: moment for path, moment in copies.items() if moment is not None}
    latest = max(copies.values(), default=0)
    if 0 <= now - latest < every:
        return {"action": "em dia", "next_in": every - (now - latest)}
    data = export_accounts(session, now)
    if not data["users"]:
        # Banco novo ou perdido: um backup vazio não vale nada, e os antigos podem ser a única cópia das contas.
        return {"action": "sem contas", "removed": 0}
    path = write_backup(data, folder / backup_name(now))
    expired = [old for old, moment in copies.items() if moment < now - KEEP_DAYS * DAY]
    for old in expired:
        old.unlink()
    # Sobra de uma gravação interrompida: não serve para restaurar e tem dados pessoais.
    for partial in folder.glob("contas-*.json.parcial"):
        started = made_at(partial.with_suffix(""))
        if started is not None and started < now - DAY:
            partial.unlink()
    return {"action": "backup", "file": path.name, "users": len(data["users"]), "removed": len(expired)}


def run_automatic(password: str, every: int) -> int:
    while True:
        wait = every
        try:
            with connect(password) as driver, driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
                report = automatic(session, BACKUPS, int(time.time()), every)
            print(json.dumps({"status": "ok", **report}, ensure_ascii=False), flush=True)
            wait = report.get("next_in", every)
        except (OSError, ValueError, KeyError, DriverError, Neo4jError) as exc:
            print(f"Erro no backup automático ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)
            wait = min(RETRY_SECONDS, every)
        time.sleep(wait)


def connect(password: str):
    return GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                                auth=(os.getenv("NEO4J_USER", "neo4j"), password), connection_timeout=10,
                                notifications_min_severity="OFF")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Grava as contas num arquivo novo em data/backups/.")
    export.add_argument("--output", type=Path, help="Caminho do arquivo (padrão: data/backups/contas-<data>.json).")
    restore = commands.add_parser("restore", help="Recria as contas e interações a partir de um arquivo.")
    restore.add_argument("--input", type=Path, required=True)
    auto = commands.add_parser("auto", help=f"Fica rodando: um backup por período, guardado por {KEEP_DAYS} dias.")
    auto.add_argument("--every-hours", type=float, default=24)
    args = parser.parse_args(argv)
    try:
        password = os.getenv("NEO4J_PASSWORD", "")
        if not password:
            raise ValueError("Defina NEO4J_PASSWORD no ambiente.")
        if args.command == "auto":
            return run_automatic(password, int(args.every_hours * 3600))
        backup = json.loads(args.input.read_text(encoding="utf-8")) if args.command == "restore" else None
        with connect(password) as driver:
            driver.verify_connectivity()
            with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
                if args.command == "export":
                    now = int(time.time())
                    data = export_accounts(session, now)
                    path = write_backup(data, args.output or BACKUPS / backup_name(now))
                    report = {"status": "ok", "action": "export", "file": str(path),
                              "users": len(data["users"]), "interactions": data["interactions"]}
                else:
                    report = {"status": "ok", "action": "restore", **restore_accounts(session, backup, deletions_beside(args.input))}
        print(json.dumps(report, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, KeyError, DriverError, Neo4jError) as exc:
        print(f"Erro no backup das contas ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
