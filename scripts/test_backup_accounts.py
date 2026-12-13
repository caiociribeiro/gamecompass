"""Backup das contas sem Neo4j: o banco é simulado por um dicionário de usuários e jogos."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backup_accounts


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def data(self):
        return self.rows

    def single(self):
        return self.rows[0]

    def consume(self):
        return None


class FakeGraph:
    """Guarda usuários e interações como o Neo4j guardaria, para exportar e restaurar."""

    def __init__(self, games):
        self.games = set(games)
        self.users = {}
        self.links = {}  # (user_id, game_id) -> props
        self.queries = []

    def run(self, query, **params):
        self.queries.append(query)
        if query.startswith("CREATE CONSTRAINT"):
            return FakeResult([])
        if query == backup_accounts.EXPORT_QUERY:
            rows = []
            for user in sorted(self.users.values(), key=lambda u: (u.get("created_at"), u["id"])):
                links = [{**props, "game_id": gid} for (uid, gid), props in self.links.items() if uid == user["id"]]
                rows.append({"user": dict(user), "interactions": links or [None]})
            return FakeResult(rows)
        if query == backup_accounts.RESTORE_USER:
            self.users[params["user"]["id"]] = dict(params["user"])
            return FakeResult([])
        if query == backup_accounts.RESTORE_INTERACTIONS:
            done = 0
            for row in params["rows"]:
                if row["game_id"] in self.games and params["uid"] in self.users:
                    self.links[(params["uid"], row["game_id"])] = dict(row["props"])
                    done += 1
            return FakeResult([{"restored": done}])
        raise AssertionError("Consulta inesperada: " + query)


ANA = {"id": "u1", "name": "Ana", "email": "ana@example.invalid", "password_hash": "$argon2id$fixture", "created_at": 10,
       "genres": ["RPG"], "themes": ["Fantasia"], "anchor_ids": ["101", "102", "103"], "hw_cpu": "CPU", "hw_ram_gb": 16}
BIA = {"id": "u2", "name": "Bia", "email": "bia@example.invalid", "password_hash": "$argon2id$fixture2", "created_at": 20,
       "genres": [], "themes": [], "anchor_ids": []}


def populated():
    graph = FakeGraph({"101", "105", "106"})
    graph.users = {"u1": dict(ANA), "u2": dict(BIA)}
    graph.links = {("u1", "105"): {"views": 2, "reaction": "liked", "reacted_at": 30},
                   ("u1", "106"): {"views": 0, "wishlisted_at": 40}}
    return graph


class BackupAccountsTests(unittest.TestCase):
    def test_export_keeps_profile_password_hash_and_interactions(self):
        backup = backup_accounts.export_accounts(populated(), now=99)
        self.assertEqual((backup["format"], backup["exported_at"], backup["interactions"]), (backup_accounts.FORMAT, 99, 2))
        ana, bia = backup["users"]
        self.assertEqual(ana["password_hash"], "$argon2id$fixture")
        self.assertEqual(ana["anchor_ids"], ["101", "102", "103"])
        self.assertEqual(ana["interactions"], [{"game_id": "105", "views": 2, "reaction": "liked", "reacted_at": 30},
                                               {"game_id": "106", "views": 0, "wishlisted_at": 40}])
        self.assertEqual(bia["interactions"], [])

    def test_restore_into_an_empty_database_gives_back_the_same_export(self):
        original = backup_accounts.export_accounts(populated(), now=99)
        empty = FakeGraph({"101", "105", "106"})
        report = backup_accounts.restore_accounts(empty, json.loads(json.dumps(original)))
        self.assertEqual(report, {"users": 2, "interactions": 2, "skipped_interactions": 0})
        self.assertEqual(backup_accounts.export_accounts(empty, now=99), original)
        # Restaurar de novo não duplica nada.
        backup_accounts.restore_accounts(empty, original)
        self.assertEqual(backup_accounts.export_accounts(empty, now=99), original)
        self.assertTrue(any(query.startswith("CREATE CONSTRAINT user_email") for query in empty.queries))

    def test_interaction_with_a_game_outside_the_catalog_is_skipped_and_counted(self):
        original = backup_accounts.export_accounts(populated(), now=99)
        without_106 = FakeGraph({"101", "105"})
        report = backup_accounts.restore_accounts(without_106, original)
        self.assertEqual(report, {"users": 2, "interactions": 1, "skipped_interactions": 1})

    def test_unknown_format_or_account_without_email_is_rejected(self):
        with self.assertRaises(ValueError):
            backup_accounts.restore_accounts(FakeGraph(set()), {"format": "outro", "users": []})
        with self.assertRaises(ValueError):
            backup_accounts.restore_accounts(FakeGraph(set()), {"format": backup_accounts.FORMAT, "users": [{"id": "u9"}]})

    def test_backup_file_is_readable_only_by_its_owner_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = backup_accounts.write_backup({"format": backup_accounts.FORMAT, "users": []}, Path(tmp) / "sub" / "contas.json")
            if os.name == "posix":  # o Windows não tem bits de permissão Unix; o backup roda no contêiner Linux
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["users"], [])
            with self.assertRaises(FileExistsError):
                backup_accounts.write_backup({"format": backup_accounts.FORMAT, "users": []}, path)

    def test_as_root_the_file_and_folder_go_to_the_owner_of_the_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            calls = []
            with patch.object(backup_accounts.os, "geteuid", return_value=0, create=True), \
                 patch.object(backup_accounts.os, "chown", side_effect=lambda path, uid, gid: calls.append((Path(path), uid, gid)), create=True):
                path = backup_accounts.write_backup({"format": backup_accounts.FORMAT, "users": []}, data / "backups" / "c.json")
            owner = data.stat()
            self.assertEqual(calls, [(data / "backups", owner.st_uid, owner.st_gid), (path, owner.st_uid, owner.st_gid)])

    def test_backups_folder_is_ignored_by_git(self):
        gitignore = backup_accounts.ROOT / ".gitignore"
        if not gitignore.exists():
            self.skipTest("Sem .gitignore aqui (ex.: contêiner com só scripts/ e data/ montados).")
        ignored = gitignore.read_text(encoding="utf-8").splitlines()
        self.assertIn("data/backups/", ignored)


if __name__ == "__main__":
    unittest.main()
