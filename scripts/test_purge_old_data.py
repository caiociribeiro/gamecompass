"""Faxina de contas paradas. A regra de datas roda sempre; a parte do banco exige GAMECOMPASS_TEST_NEO4J=1."""
import io
import json
import os
import time
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from neo4j import GraphDatabase

import purge_old_data
from purge_old_data import ACCOUNT_DAYS, DAY, purge

ENABLED = os.getenv("GAMECOMPASS_TEST_NEO4J") == "1"


class PurgeCommandTests(unittest.TestCase):
    def test_accounts_are_kept_for_two_years(self):
        self.assertEqual(ACCOUNT_DAYS, 730)

    def test_missing_password_is_reported_without_touching_the_database(self):
        err = io.StringIO()
        with patch.dict(os.environ, {"NEO4J_PASSWORD": ""}), patch.object(purge_old_data.GraphDatabase, "driver") as driver, redirect_stderr(err):
            self.assertEqual(purge_old_data.main([]), 1)
        driver.assert_not_called()
        self.assertIn("NEO4J_PASSWORD", err.getvalue())

    def test_report_has_only_counts(self):
        out = io.StringIO()
        with patch.dict(os.environ, {"NEO4J_PASSWORD": "x"}), patch.object(purge_old_data, "run_once", return_value={"accounts": 1, "sessions": 2, "attempts": 3}), redirect_stdout(out):
            self.assertEqual(purge_old_data.main(["--dry-run"]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"status": "ok", "dry_run": True, "accounts": 1, "sessions": 2, "attempts": 3})


@unittest.skipUnless(ENABLED, "Defina GAMECOMPASS_TEST_NEO4J=1 com o Neo4j ativo para executar.")
class PurgeNeo4jTests(unittest.TestCase):
    """Tudo acontece numa transação desfeita no fim: nenhuma conta real do banco é tocada."""

    def setUp(self):
        driver = GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                                      auth=(os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]))
        self.addCleanup(driver.close)
        session = driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j"))
        self.addCleanup(session.close)
        self.tx = session.begin_transaction()
        self.addCleanup(self.tx.rollback)
        self.tag, self.now = uuid.uuid4().hex, int(time.time())

    def user(self, name, **dates):
        self.tx.run("CREATE (:User {id: $id, email: $id, tag: $tag})", id=f"{name}-{self.tag}", tag=self.tag).consume()
        self.tx.run("MATCH (u:User {id: $id}) SET u += $dates", id=f"{name}-{self.tag}", dates=dates).consume()

    def left(self):
        rows = self.tx.run("MATCH (u:User {tag: $tag}) RETURN u.id AS id", tag=self.tag).data()
        return {row["id"].split("-")[0] for row in rows}

    def test_only_accounts_idle_for_two_years_leave_with_everything_they_own(self):
        old, recent = self.now - ACCOUNT_DAYS * DAY - 1, self.now - ACCOUNT_DAYS * DAY + 60
        self.user("parada", created_at=old - DAY, last_login_at=old)
        self.user("ativa", created_at=old - DAY, last_login_at=recent)
        self.user("antiga", created_at=old)  # conta de antes do registro de login
        self.user("editada", created_at=old, profile_updated_at=recent)
        self.user("semdata")
        self.tx.run("MATCH (u:User {id: $id}) CREATE (u)-[:HAS_SESSION]->(:Session {token_hash: $tag, expires_at: $exp}),"
                    " (u)-[:SUGGESTED]->(:SuggestionRun {id: $tag}), (u)-[:INTERACTED]->(:Game {id: $tag})",
                    id=f"parada-{self.tag}", tag=self.tag, exp=self.now + 999).consume()
        self.assertGreaterEqual(purge(self.tx, self.now, dry_run=True)["accounts"], 2)
        self.assertEqual(len(self.left()), 5, "a simulação não apaga nada")
        self.assertGreaterEqual(purge(self.tx, self.now)["accounts"], 2)
        self.assertEqual(self.left(), {"ativa", "editada", "semdata"})
        rest = self.tx.run("MATCH (n) WHERE (n:Session AND n.token_hash = $tag) OR (n:SuggestionRun AND n.id = $tag)"
                           " RETURN count(n) AS n", tag=self.tag).single()["n"]
        self.assertEqual(rest, 0)
        self.assertEqual(self.tx.run("MATCH (g:Game {id: $tag}) RETURN count(g) AS n", tag=self.tag).single()["n"], 1)

    def test_deletion_marks_last_as_long_as_an_idle_account(self):
        # Depois disso a marca não faz falta: num backup tão antigo, a própria conta já está parada e sai na limpeza.
        self.tx.run("UNWIND [[-1, 'velha'], [60, 'nova']] AS item CREATE (:DeletedAccount {id: item[1] + $tag, deleted_at: $limit + item[0]})",
                    tag=self.tag, limit=self.now - ACCOUNT_DAYS * DAY).consume()
        purge(self.tx, self.now)
        left = self.tx.run("MATCH (d:DeletedAccount) WHERE d.id ENDS WITH $tag RETURN d.id AS id", tag=self.tag).data()
        self.assertEqual([row["id"] for row in left], [f"nova{self.tag}"])

    def test_expired_sessions_and_attempts_leave_and_valid_ones_stay(self):
        self.user("ativa", created_at=self.now)
        self.tx.run("MATCH (u:User {tag: $tag}) UNWIND [[-1, 'velha'], [60, 'valida']] AS item"
                    " CREATE (u)-[:HAS_SESSION]->(:Session {token_hash: item[1] + $tag, expires_at: $now + item[0]}),"
                    " (:LoginAttempt {key: item[1] + $tag, expires_at: $now + item[0]})", tag=self.tag, now=self.now).consume()
        purge(self.tx, self.now)
        keys = self.tx.run("MATCH (n) WHERE (n:Session AND n.token_hash ENDS WITH $tag) OR (n:LoginAttempt AND n.key ENDS WITH $tag)"
                           " RETURN coalesce(n.token_hash, n.key) AS key", tag=self.tag).data()
        self.assertEqual([row["key"] for row in keys], [f"valida{self.tag}"] * 2)


if __name__ == "__main__":
    unittest.main()
