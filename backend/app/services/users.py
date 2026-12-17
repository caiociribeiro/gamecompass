"""Contas, sessões e perfil de jogo no Neo4j.

(:User)-[:HAS_SESSION]->(:Session) e (:User)-[:INTERACTED]->(:Game), uma única
relação por par com a reação (liked/disliked), o número de visualizações e as
datas. A recarga do catálogo só troca as arestas de gênero e tag, então as
interações sobrevivem. O perfil fica como propriedades do próprio
User; os jogos âncora são ids Steam, sem relacionamento com :Game, para que a
recarga do catálogo não afete contas.
"""

import threading
import uuid

from .suggestion_history import KEEP_RUNS, game_ids, run_from

from neo4j.exceptions import ConstraintError

SCHEMA = (
    "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE",
    "CREATE CONSTRAINT user_email IF NOT EXISTS FOR (u:User) REQUIRE u.email IS UNIQUE",
    "CREATE CONSTRAINT session_token IF NOT EXISTS FOR (s:Session) REQUIRE s.token_hash IS UNIQUE",
    "CREATE CONSTRAINT login_attempt_key IF NOT EXISTS FOR (a:LoginAttempt) REQUIRE a.key IS UNIQUE",
    "CREATE CONSTRAINT deleted_account_id IF NOT EXISTS FOR (d:DeletedAccount) REQUIRE d.id IS UNIQUE",
)


class EmailTaken(Exception):
    pass


def account_from(row: dict) -> dict:
    """Formato da conta enviado ao navegador: sem hash da senha e sem e-mail (veja /me/account)."""
    hardware = None
    if row.get("hw_cpu") and row.get("hw_gpu") and row.get("hw_ram_gb") and row.get("hw_os"):
        hardware = {"cpuId": row["hw_cpu"], "gpuId": row["hw_gpu"], "ramGb": int(row["hw_ram_gb"]), "os": row["hw_os"]}
        if row.get("hw_windows_version"):
            hardware["windowsVersion"] = row["hw_windows_version"]
    return {"id": row["id"], "name": row["name"],
            "genres": list(row.get("genres") or []), "themes": list(row.get("themes") or []),
            "anchorIds": list(row.get("anchor_ids") or []), "hardware": hardware, "avatar": row.get("avatar")}


def interaction_from(row: dict) -> dict:
    """Formato público de uma interação: só o jogo, a reação, as visualizações, a lista quero jogar e as datas."""
    rel = row["rel"]
    return {"gameId": row["game_id"], "title": row.get("title"), "reaction": rel.get("reaction"),
            "views": int(rel.get("views") or 0), "reactedAt": rel.get("reacted_at"),
            "firstViewedAt": rel.get("first_viewed_at"), "lastViewedAt": rel.get("last_viewed_at"),
            "wishlistedAt": rel.get("wishlisted_at")}


def profile_properties(changes: dict) -> dict:
    """Converte campos do perfil em propriedades; None remove a propriedade no Neo4j."""
    props: dict = {}
    if "name" in changes:
        props["name"] = changes["name"]
    for field, prop in (("genres", "genres"), ("themes", "themes"), ("anchorIds", "anchor_ids")):
        if field in changes:
            props[prop] = list(changes[field])
    if "avatar" in changes:
        props["avatar"] = changes["avatar"]
    if "hardware" in changes:
        hardware = changes["hardware"] or {}
        props.update(hw_cpu=hardware.get("cpuId"), hw_gpu=hardware.get("gpuId"), hw_ram_gb=hardware.get("ramGb"),
                     hw_os=hardware.get("os"), hw_windows_version=hardware.get("windowsVersion"))
    return props


class UserStore:
    def __init__(self, driver, database: str):
        self.driver, self.database = driver, database
        self._schema_ready = False
        self._lock = threading.Lock()

    def _run(self, query: str, **params) -> list[dict]:
        with self.driver.session(database=self.database) as session:
            return session.run(query, **params).data()

    def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            for statement in SCHEMA:
                self._run(statement)
            self._schema_ready = True

    def create_user(self, *, name: str, email: str, password_hash: str, now: int) -> dict:
        self.ensure_schema()
        try:
            rows = self._run(
                "CREATE (u:User {id: $id, name: $name, email: $email, password_hash: $hash, created_at: $now,"
                " adult_declared_at: $now, genres: [], themes: [], anchor_ids: []}) RETURN u {.*} AS user",
                id=str(uuid.uuid4()), name=name, email=email, hash=password_hash, now=now)
        except ConstraintError as exc:
            raise EmailTaken(email) from exc
        return rows[0]["user"]

    def find_by_email(self, email: str) -> dict | None:
        rows = self._run("MATCH (u:User {email: $email}) RETURN u {.*} AS user", email=email)
        return rows[0]["user"] if rows else None

    def create_session(self, *, user_id: str, token_hash: str, now: int, expires_at: int) -> None:
        """Abre a sessão e anota o login: contas sem login há dois anos são apagadas por scripts/purge_old_data.py."""
        self.ensure_schema()
        self._run("MATCH (:User {id: $uid})-[:HAS_SESSION]->(old:Session) WHERE old.expires_at <= $now DETACH DELETE old",
                  uid=user_id, now=now)
        rows = self._run(
            "MATCH (u:User {id: $uid}) SET u.last_login_at = $now"
            " CREATE (u)-[:HAS_SESSION]->(s:Session {token_hash: $hash, created_at: $now,"
            " expires_at: $exp}) RETURN s.token_hash AS hash", uid=user_id, hash=token_hash, now=now, exp=expires_at)
        if not rows:
            raise LookupError("Usuário inexistente.")

    def user_for_session(self, token_hash: str, now: int) -> dict | None:
        rows = self._run(
            "MATCH (u:User)-[:HAS_SESSION]->(s:Session {token_hash: $hash}) WHERE s.expires_at > $now"
            " RETURN u {.*} AS user", hash=token_hash, now=now)
        return rows[0]["user"] if rows else None

    def delete_session(self, token_hash: str) -> None:
        self._run("MATCH (s:Session {token_hash: $hash}) DETACH DELETE s", hash=token_hash)

    def set_password(self, *, user_id: str, password_hash: str, keep_token_hash: str, now: int) -> None:
        """Troca o hash e encerra as demais sessões da conta."""
        self._run("MATCH (u:User {id: $uid}) SET u.password_hash = $hash, u.password_changed_at = $now",
                  uid=user_id, hash=password_hash, now=now)
        self._run("MATCH (:User {id: $uid})-[:HAS_SESSION]->(s:Session) WHERE s.token_hash <> $keep DETACH DELETE s",
                  uid=user_id, keep=keep_token_hash)

    def set_email(self, *, user_id: str, email: str) -> None:
        try:
            self._run("MATCH (u:User {id: $uid}) SET u.email = $email", uid=user_id, email=email)
        except ConstraintError as exc:
            raise EmailTaken(email) from exc

    def list_sessions(self, user_id: str, now: int) -> list[dict]:
        """Só as datas: o código da sessão não sai do banco."""
        return self._run("MATCH (:User {id: $uid})-[:HAS_SESSION]->(s:Session) WHERE s.expires_at > $now"
                         " RETURN s.created_at AS createdAt, s.expires_at AS expiresAt ORDER BY s.created_at", uid=user_id, now=now)

    def delete_user(self, user_id: str, now: int) -> bool:
        """Apaga a conta, as sessões, as interações (reações, visualizações, quero jogar) e o histórico de sugestões.

        Fica só um :DeletedAccount com o código aleatório da conta e a data, sem nome nem e-mail: é o que impede
        scripts/backup_accounts.py de trazer a conta de volta ao restaurar um backup antigo.
        """
        rows = self._run(
            "MATCH (u:User {id: $uid}) OPTIONAL MATCH (u)-[:HAS_SESSION]->(s:Session)"
            " WITH u, collect(s) AS sessions FOREACH (s IN sessions | DETACH DELETE s)"
            " WITH u OPTIONAL MATCH (u)-[:SUGGESTED]->(r:SuggestionRun)"
            " WITH u, collect(r) AS runs FOREACH (r IN runs | DETACH DELETE r)"
            " WITH u, u.id AS id DETACH DELETE u MERGE (d:DeletedAccount {id: id}) SET d.deleted_at = $now"
            " RETURN count(*) AS removed", uid=user_id, now=now)
        return bool(rows and rows[0]["removed"])

    def update_profile(self, *, user_id: str, changes: dict, now: int) -> dict | None:
        rows = self._run("MATCH (u:User {id: $uid}) SET u += $props, u.profile_updated_at = $now RETURN u {.*} AS user",
                         uid=user_id, props=profile_properties(changes), now=now)
        return rows[0]["user"] if rows else None

    # Tentativas contadas pelos limites (compartilhadas por todos os processos da API). `key` já vem em SHA-256.
    def take_attempt(self, *, key: str, now: float, since: float, limit: int) -> bool:
        """Conta a tentativa se ainda houver espaço na janela. Devolve False, sem contar, se o limite já foi atingido."""
        self.ensure_schema()
        # O primeiro SET trava o nó; só então a lista é lida e regravada, sem perder tentativas simultâneas.
        rows = self._run(
            "MERGE (a:LoginAttempt {key: $key}) SET a.updated_at = $now, a.expires_at = $expires"
            " WITH a, [t IN coalesce(a.failures, []) WHERE t > $since] AS recent"
            " SET a.failures = CASE WHEN size(recent) < $limit THEN recent + [$now] ELSE recent END"
            " RETURN size(recent) < $limit AS allowed",
            key=key, now=now, since=since, limit=limit, expires=now + (now - since))
        # Faxina: chaves sem tentativa recente não servem mais para nada.
        # Cada limite tem sua janela (login: 5 minutos; cadastro: 1 hora), por isso o prazo fica no próprio nó.
        self._run("MATCH (a:LoginAttempt) WHERE coalesce(a.expires_at, a.updated_at) <= $now DELETE a", now=now)
        return rows[0]["allowed"]

    def release_attempt(self, *, key: str, moment: float) -> None:
        self._run("MATCH (a:LoginAttempt {key: $key}) SET a.updated_at = a.updated_at"
                  " WITH a SET a.failures = [t IN a.failures WHERE t <> $moment]", key=key, moment=moment)

    def clear_failures(self, *, key: str) -> None:
        self._run("MATCH (a:LoginAttempt {key: $key}) DELETE a", key=key)

    # Interações com jogos. O jogo precisa existir no grafo; o catálogo não é alterado.

    def record_view(self, *, user_id: str, game_id: str, now: int) -> dict | None:
        return self._interaction(
            "MATCH (u:User {id: $uid}), (g:Game {id: $gid}) MERGE (u)-[r:INTERACTED]->(g)"
            " ON CREATE SET r.views = 1, r.first_viewed_at = $now"
            " ON MATCH SET r.views = coalesce(r.views, 0) + 1"
            " SET r.last_viewed_at = $now RETURN g.id AS game_id, g.title AS title, r {.*} AS rel",
            uid=user_id, gid=game_id, now=now)

    def set_reaction(self, *, user_id: str, game_id: str, reaction: str | None, now: int) -> dict | None:
        return self._interaction(
            "MATCH (u:User {id: $uid}), (g:Game {id: $gid}) MERGE (u)-[r:INTERACTED]->(g)"
            " ON CREATE SET r.views = 0 SET r.reaction = $reaction, r.reacted_at = CASE WHEN $reaction IS NULL THEN NULL ELSE $now END"
            " RETURN g.id AS game_id, g.title AS title, r {.*} AS rel",
            uid=user_id, gid=game_id, reaction=reaction, now=now)

    def set_wishlist(self, *, user_id: str, game_id: str, saved: bool, now: int) -> dict | None:
        """Lista quero jogar: só marca o jogo; não entra no cálculo das sugestões."""
        return self._interaction(
            "MATCH (u:User {id: $uid}), (g:Game {id: $gid}) MERGE (u)-[r:INTERACTED]->(g)"
            " ON CREATE SET r.views = 0"
            " SET r.wishlisted_at = CASE WHEN $saved THEN coalesce(r.wishlisted_at, $now) ELSE NULL END"
            " RETURN g.id AS game_id, g.title AS title, r {.*} AS rel",
            uid=user_id, gid=game_id, saved=saved, now=now)

    def _interaction(self, query: str, **params) -> dict | None:
        rows = self._run(query, **params)
        if not rows:
            return None
        found = interaction_from(rows[0])
        if not found["reaction"] and not found["views"] and not found["wishlistedAt"]:
            # Reação ou marcação removida de um jogo nunca visto: não deixa uma relação vazia no grafo.
            self._run("MATCH (:User {id: $uid})-[r:INTERACTED]->(:Game {id: $gid}) DELETE r",
                      uid=params["uid"], gid=params["gid"])
        return found

    # Histórico de sugestões: (:User)-[:SUGGESTED]->(:SuggestionRun), um retrato por resultado diferente.

    def record_suggestions(self, *, user_id: str, run: dict, now: int) -> str:
        """Grava o retrato, ou só renova a data se o resultado for igual ao último. Devolve "created" ou "seen"."""
        last = self._run(
            "MATCH (:User {id: $uid})-[:SUGGESTED]->(r:SuggestionRun) RETURN r.id AS id, r.signature AS signature"
            " ORDER BY r.created_at DESC, r.id DESC LIMIT 1", uid=user_id)
        if last and last[0]["signature"] == run["signature"]:
            self._run("MATCH (r:SuggestionRun {id: $id}) SET r.last_seen_at = $now", id=last[0]["id"], now=now)
            return "seen"
        self._run("MATCH (u:User {id: $uid}) CREATE (u)-[:SUGGESTED]->(r:SuggestionRun) SET r = $props",
                  uid=user_id, props={**run, "id": str(uuid.uuid4())})
        self._run("MATCH (:User {id: $uid})-[:SUGGESTED]->(r:SuggestionRun)"
                  " WITH r ORDER BY r.created_at DESC, r.id DESC SKIP $keep DETACH DELETE r", uid=user_id, keep=KEEP_RUNS)
        return "created"

    def list_suggestions(self, user_id: str) -> list[dict]:
        runs = [row["run"] for row in self._run(
            "MATCH (:User {id: $uid})-[:SUGGESTED]->(r:SuggestionRun) RETURN r {.*} AS run"
            " ORDER BY r.created_at DESC, r.id DESC", uid=user_id)]
        ids = sorted(set().union(*(game_ids(run) for run in runs))) if runs else []
        titles = {row["id"]: row["title"] for row in self._run(
            "MATCH (g:Game) WHERE g.id IN $ids RETURN g.id AS id, g.title AS title", ids=ids)} if ids else {}
        return [run_from(run, titles) for run in runs]

    def clear_suggestions(self, user_id: str) -> int:
        rows = self._run("MATCH (:User {id: $uid})-[:SUGGESTED]->(r:SuggestionRun) DETACH DELETE r RETURN count(r) AS removed",
                         uid=user_id)
        return int(rows[0]["removed"]) if rows else 0

    def list_interactions(self, user_id: str) -> list[dict]:
        rows = self._run(
            "MATCH (:User {id: $uid})-[r:INTERACTED]->(g:Game) RETURN g.id AS game_id, g.title AS title, r {.*} AS rel"
            " ORDER BY coalesce(r.reacted_at, r.last_viewed_at, r.wishlisted_at, 0) DESC, g.id", uid=user_id)
        return [interaction_from(row) for row in rows]

    def clear_interactions(self, user_id: str) -> int:
        """Apaga visualizações e reações; a lista quero jogar fica, porque é escolha da pessoa e não histórico."""
        rows = self._run(
            "MATCH (:User {id: $uid})-[r:INTERACTED]->(:Game)"
            " WITH r, r.wishlisted_at IS NOT NULL AS keep"
            " FOREACH (_ IN CASE WHEN keep THEN [1] ELSE [] END |"
            "   SET r.views = 0 REMOVE r.reaction, r.reacted_at, r.first_viewed_at, r.last_viewed_at)"
            " FOREACH (_ IN CASE WHEN keep THEN [] ELSE [1] END | DELETE r)"
            " RETURN count(*) AS removed", uid=user_id)
        return int(rows[0]["removed"]) if rows else 0
