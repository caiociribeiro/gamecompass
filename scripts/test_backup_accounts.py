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
        self.runs = {}  # histórico: (user_id, run_id) -> props
        self.deleted = {}  # código da conta excluída -> data
        self.queries = []

    def run(self, query, **params):
        self.queries.append(query)
        if query.startswith("CREATE CONSTRAINT"):
            return FakeResult([])
        if query == backup_accounts.EXPORT_QUERY:
            rows = []
            for user in sorted(self.users.values(), key=lambda u: (u.get("created_at"), u["id"])):
                links = [{**props, "game_id": gid} for (uid, gid), props in self.links.items() if uid == user["id"]]
                rows.append({"user": dict(user), "interactions": links or [None],
                             "suggestions": [dict(run) for (uid, _), run in self.runs.items() if uid == user["id"]]})
            return FakeResult(rows)
        if query == backup_accounts.DELETED_QUERY:
            return FakeResult([{"id": key, "deleted_at": when} for key, when in sorted(self.deleted.items())])
        if query == backup_accounts.RESTORE_DELETED:
            for row in params["rows"]:
                self.deleted.setdefault(row["id"], row["deleted_at"])
            return FakeResult([])
        if query == backup_accounts.RESTORE_USER:
            user = dict(params["user"])
            if any(other["email"] == user["email"] and key != user["id"] for key, other in self.users.items()):
                return FakeResult([])
            self.users[user["id"]] = user
            return FakeResult([{"id": user["id"]}])
        if query == backup_accounts.RESTORE_SUGGESTIONS:
            for run in params["rows"]:
                self.runs[(params["uid"], run["id"])] = dict(run)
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
    graph.runs = {("u1", "r1"): {"id": "r1", "created_at": 50, "item_ids": ["105"], "item_affinities": [70]}}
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
        self.assertEqual(([run["id"] for run in ana["suggestions"]], bia["suggestions"]), (["r1"], []))

    def test_restore_into_an_empty_database_gives_back_the_same_export(self):
        original = backup_accounts.export_accounts(populated(), now=99)
        empty = FakeGraph({"101", "105", "106"})
        report = backup_accounts.restore_accounts(empty, json.loads(json.dumps(original)))
        self.assertEqual(report, {"users": 2, "interactions": 2, "skipped_interactions": 0, "skipped_deleted": 0, "skipped_emails": 0})
        self.assertEqual(backup_accounts.export_accounts(empty, now=99), original)
        # Restaurar de novo não duplica nada.
        backup_accounts.restore_accounts(empty, original)
        self.assertEqual(backup_accounts.export_accounts(empty, now=99), original)
        self.assertTrue(any(query.startswith("CREATE CONSTRAINT user_email") for query in empty.queries))

    def test_deleted_account_does_not_come_back_from_an_old_backup(self):
        graph = populated()
        old = backup_accounts.export_accounts(graph, now=99)
        self.assertEqual(old["deleted"], [])
        del graph.users["u1"]
        graph.deleted["u1"] = 100
        report = backup_accounts.restore_accounts(graph, old)
        self.assertEqual((report["users"], report["skipped_deleted"], report["interactions"]), (1, 1, 0))
        self.assertEqual(set(graph.users), {"u2"})

    def test_deletions_noted_in_newer_backups_count_even_in_an_empty_database(self):
        graph = populated()
        old = backup_accounts.export_accounts(graph, now=99)
        del graph.users["u1"]
        graph.deleted["u1"] = 100
        new = backup_accounts.export_accounts(graph, now=101)
        self.assertEqual(new["deleted"], [{"id": "u1", "deleted_at": 100}])
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in (("contas-1.json", old), ("contas-2.json", new), ("contas-3.json", {"users": []})):
                (Path(tmp) / name).write_text(json.dumps(content), encoding="utf-8")
            (Path(tmp) / "contas-4.json").write_text("{quebrado", encoding="utf-8")
            (Path(tmp) / "outro.json").write_text("[]", encoding="utf-8")
            known = backup_accounts.deletions_beside(Path(tmp) / "contas-1.json")
        self.assertEqual(known, [{"id": "u1", "deleted_at": 100}])
        empty = FakeGraph({"101", "105", "106"})
        backup_accounts.restore_accounts(empty, old, known)
        self.assertEqual((set(empty.users), empty.deleted), ({"u2"}, {"u1": 100}), "a marca volta junto, para a próxima restauração")

    def test_email_now_used_by_another_account_is_skipped_instead_of_stopping_halfway(self):
        old = backup_accounts.export_accounts(populated(), now=99)
        graph = FakeGraph({"105", "106"})
        graph.users = {"u3": {"id": "u3", "email": ANA["email"], "name": "Outra"}}
        report = backup_accounts.restore_accounts(graph, old)
        self.assertEqual((report["users"], report["skipped_emails"], report["interactions"]), (1, 1, 0))
        self.assertEqual((set(graph.users), graph.users["u3"]["name"]), ({"u2", "u3"}, "Outra"))

    def test_interaction_with_a_game_outside_the_catalog_is_skipped_and_counted(self):
        original = backup_accounts.export_accounts(populated(), now=99)
        without_106 = FakeGraph({"101", "105"})
        report = backup_accounts.restore_accounts(without_106, original)
        self.assertEqual(report, {"users": 2, "interactions": 1, "skipped_interactions": 1, "skipped_deleted": 0, "skipped_emails": 0})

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

    def names(self, folder):
        return sorted(path.name for path in Path(folder).iterdir())

    def test_daily_backup_waits_a_day_and_removes_copies_older_than_thirty_days(self):
        now = 1797500000  # 17/12/2026
        stamp = lambda days: backup_accounts.backup_name(now - int(days * 86400))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "backups"
            first = backup_accounts.automatic(populated(), folder, now)
            self.assertEqual((first["action"], first["users"], first["removed"]), ("backup", 2, 0))
            self.assertEqual(self.names(folder), [stamp(0)])
            again = backup_accounts.automatic(populated(), folder, now + 3600)
            self.assertEqual((again["action"], again["next_in"]), ("em dia", 23 * 3600))
            others = ["neo4j-5.23.0.tar.gz", "contas-antes-da-prova.json", "contas-20200101-000000.json.bak"]
            for name in (stamp(29.9), stamp(31), stamp(400), *others):
                (folder / name).write_text("{}", encoding="utf-8")
            later = backup_accounts.automatic(populated(), folder, now + 86400)
            self.assertEqual((later["action"], later["removed"]), ("backup", 3))
            self.assertEqual(self.names(folder), sorted([stamp(0), stamp(-1), *others]), "só apaga o que tem o nome e a data do próprio backup")

    def test_empty_database_never_replaces_or_removes_the_old_copies(self):
        now = 1797500000
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / backup_accounts.backup_name(now - 60 * 86400)
            old.write_text("{}", encoding="utf-8")
            report = backup_accounts.automatic(FakeGraph(set()), Path(tmp), now)
            self.assertEqual((report["action"], report["removed"]), ("sem contas", 0))
            self.assertEqual(self.names(tmp), [old.name])

    def test_half_written_file_left_by_a_crash_is_removed_the_next_day(self):
        now = 1797500000
        with tempfile.TemporaryDirectory() as tmp:
            crashed, writing = (backup_accounts.backup_name(now - age) + ".parcial" for age in (2 * 86400, 60))
            for name in (crashed, writing):
                (Path(tmp) / name).write_text("{", encoding="utf-8")
            backup_accounts.automatic(populated(), Path(tmp), now)
            self.assertEqual(self.names(tmp), sorted([writing, backup_accounts.backup_name(now)]))

    def test_failed_backup_keeps_the_old_copies(self):
        now = 1797500000
        with tempfile.TemporaryDirectory() as tmp, patch.object(backup_accounts, "write_backup", side_effect=OSError("disco cheio")):
            old = Path(tmp) / backup_accounts.backup_name(now - 60 * 86400)
            old.write_text("{}", encoding="utf-8")
            with self.assertRaises(OSError):
                backup_accounts.automatic(populated(), Path(tmp), now)
            self.assertTrue(old.exists())

    def test_backups_folder_is_ignored_by_git(self):
        gitignore = backup_accounts.ROOT / ".gitignore"
        if not gitignore.exists():
            self.skipTest("Sem .gitignore aqui (ex.: contêiner com só scripts/ e data/ montados).")
        ignored = gitignore.read_text(encoding="utf-8").splitlines()
        self.assertIn("data/backups/", ignored)


if __name__ == "__main__":
    unittest.main()
