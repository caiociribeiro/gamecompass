"""Verificação real da persistência de contas no Neo4j.

Só roda com GAMECOMPASS_TEST_NEO4J=1 e o banco do Compose ativo. Usa e-mails
únicos de teste e apaga o que criou; não toca em jogos, CPUs ou GPUs.
"""

from concurrent.futures import ThreadPoolExecutor
import os
import time
import unittest
import uuid

from neo4j import GraphDatabase

from app.core.config import settings
from app.services.users import EmailTaken, UserStore, account_from

ENABLED = os.getenv('GAMECOMPASS_TEST_NEO4J') == '1'


@unittest.skipUnless(ENABLED, 'Defina GAMECOMPASS_TEST_NEO4J=1 com o Neo4j ativo para executar.')
class UserStoreNeo4jTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
        cls.store = UserStore(cls.driver, settings.neo4j_database)
        cls.tag = uuid.uuid4().hex[:10]

    @classmethod
    def tearDownClass(cls):
        with cls.driver.session(database=settings.neo4j_database) as session:
            session.run("MATCH (u:User) WHERE u.email ENDS WITH $suffix OPTIONAL MATCH (u)-[:SUGGESTED]->(r:SuggestionRun)"
                        " DETACH DELETE r", suffix=f'-{cls.tag}@example.invalid').consume()
            session.run("MATCH (u:User) WHERE u.email ENDS WITH $suffix OPTIONAL MATCH (u)-[:HAS_SESSION]->(s:Session)"
                        " DETACH DELETE s, u", suffix=f'-{cls.tag}@example.invalid').consume()
        cls.driver.close()

    def test_cleanup_respects_the_window_of_each_limit(self):
        # O limite de cadastros dura 1 hora; a faxina de um login (5 minutos) não pode zerá-lo antes disso.
        hour, login = f'teste-hora-{self.tag}', f'teste-login-{self.tag}'
        now = time.time()
        try:
            take = self.store.take_attempt
            self.assertTrue(take(key=hour, now=now - 1800, since=now - 1800 - 3600, limit=1))
            take(key=login, now=now, since=now - 300, limit=5)
            self.assertFalse(take(key=hour, now=now, since=now - 3600, limit=1), 'continua contando depois da faxina do login')
            take(key=login, now=now + 3601, since=now + 3301, limit=5)
            with self.driver.session(database=settings.neo4j_database) as session:
                left = session.run("MATCH (a:LoginAttempt {key: $key}) RETURN count(a) AS n", key=hour).single()['n']
            self.assertEqual(left, 0, 'depois de 1 hora, a chave sai do banco')
        finally:
            self.store.clear_failures(key=hour)
            self.store.clear_failures(key=login)

    def test_login_failures_are_counted_once_for_all_processes(self):
        key = f'teste-limitador-{self.tag}'
        try:
            take = lambda now, since=0: self.store.take_attempt(key=key, now=now, since=since, limit=2)
            self.assertEqual([take(100.0), take(200.0), take(210.0)], [True, True, False])
            # Falhas antes de `since` deixam de contar.
            self.assertEqual([take(300.0, 150.0), take(310.0, 150.0)], [True, False])
            self.store.release_attempt(key=key, moment=300.0)
            self.assertTrue(take(320.0, 150.0))
            self.store.clear_failures(key=key)
            self.assertTrue(take(330.0))
        finally:
            self.store.clear_failures(key=key)

    def test_simultaneous_attempts_never_pass_the_limit(self):
        key, now = f'teste-corrida-{self.tag}', time.time()
        try:
            with ThreadPoolExecutor(30) as pool:
                allowed = list(pool.map(lambda step: self.store.take_attempt(
                    key=key, now=now + step / 1000, since=now - 300, limit=5), range(90)))
            self.assertEqual(sum(allowed), 5)
        finally:
            self.store.clear_failures(key=key)

    def email(self, name):
        return f'{name}-{self.tag}@example.invalid'

    def test_account_keeps_the_adult_declaration_and_the_last_login(self):
        now = int(time.time())
        user = self.store.create_user(name='Caio', email=self.email('login'), password_hash='h', now=now)
        self.assertEqual(user['adult_declared_at'], now)
        self.store.create_session(user_id=user['id'], token_hash=f'l1-{self.tag}', now=now + 50, expires_at=now + 100)
        self.assertEqual(self.store.find_by_email(self.email('login'))['last_login_at'], now + 50)

    def test_email_change_respects_other_accounts_and_sessions_are_listed(self):
        now = int(time.time())
        one = self.store.create_user(name='Eva', email=self.email('antigo'), password_hash='h', now=now)
        self.store.create_user(name='Leo', email=self.email('ocupado'), password_hash='h', now=now)
        with self.assertRaises(EmailTaken):
            self.store.set_email(user_id=one['id'], email=self.email('ocupado'))
        self.store.set_email(user_id=one['id'], email=self.email('novo'))
        self.assertEqual(self.store.find_by_email(self.email('novo'))['id'], one['id'])
        self.assertIsNone(self.store.find_by_email(self.email('antigo')))
        self.store.create_session(user_id=one['id'], token_hash=f'e1-{self.tag}', now=now, expires_at=now + 100)
        self.assertEqual(self.store.list_sessions(one['id'], now), [{'createdAt': now, 'expiresAt': now + 100}])
        self.assertEqual(self.store.list_sessions(one['id'], now + 100), [])

    def test_full_account_lifecycle_on_real_database(self):
        now = int(time.time())
        ana = self.store.create_user(name='Ana', email=self.email('ana'), password_hash='hash-a', now=now)
        bia = self.store.create_user(name='Bia', email=self.email('bia'), password_hash='hash-b', now=now)
        with self.assertRaises(EmailTaken):
            self.store.create_user(name='Outra', email=self.email('ana'), password_hash='x', now=now)
        self.assertEqual(self.store.find_by_email(self.email('ana'))['id'], ana['id'])

        self.store.create_session(user_id=ana['id'], token_hash=f'a1-{self.tag}', now=now, expires_at=now + 100)
        self.store.create_session(user_id=ana['id'], token_hash=f'a2-{self.tag}', now=now, expires_at=now + 100)
        self.store.create_session(user_id=bia['id'], token_hash=f'b1-{self.tag}', now=now, expires_at=now + 100)
        self.assertEqual(self.store.user_for_session(f'a1-{self.tag}', now)['id'], ana['id'])
        self.assertIsNone(self.store.user_for_session(f'a1-{self.tag}', now + 100))  # expirada
        self.assertIsNone(self.store.user_for_session('inexistente', now))

        hardware = {'cpuId': 'AMD Ryzen 5 3600', 'gpuId': 'NVIDIA GeForce RTX 5070 12GB', 'ramGb': 16,
                    'os': 'Windows', 'windowsVersion': '11'}
        saved = account_from(self.store.update_profile(user_id=ana['id'], now=now, changes={
            'genres': ['RPG'], 'themes': ['Fantasia'], 'anchorIds': ['101', '102', '103'], 'hardware': hardware}))
        self.assertEqual(saved['hardware'], hardware)
        self.assertEqual(saved['anchorIds'], ['101', '102', '103'])
        self.assertEqual(account_from(self.store.find_by_email(self.email('bia')))['hardware'], None)  # isolamento
        self.assertEqual(account_from(self.store.find_by_email(self.email('bia')))['genres'], [])

        cleared = account_from(self.store.update_profile(user_id=ana['id'], now=now, changes={'hardware': None}))
        self.assertIsNone(cleared['hardware'])
        self.assertEqual(cleared['genres'], ['RPG'])
        with self.driver.session(database=settings.neo4j_database) as session:
            props = session.run("MATCH (u:User {id: $id}) RETURN keys(u) AS keys", id=ana['id']).single()['keys']
        self.assertFalse([key for key in props if key.startswith('hw_')])

        self.store.set_password(user_id=ana['id'], password_hash='hash-novo', keep_token_hash=f'a2-{self.tag}', now=now)
        self.assertEqual(self.store.find_by_email(self.email('ana'))['password_hash'], 'hash-novo')
        self.assertIsNone(self.store.user_for_session(f'a1-{self.tag}', now))
        self.assertIsNotNone(self.store.user_for_session(f'a2-{self.tag}', now))
        self.assertIsNotNone(self.store.user_for_session(f'b1-{self.tag}', now))  # outra conta intacta

        self.store.delete_session(f'a2-{self.tag}')
        self.assertIsNone(self.store.user_for_session(f'a2-{self.tag}', now))


    def test_interactions_use_one_relationship_per_game(self):
        now = int(time.time())
        ana = self.store.create_user(name='Ana', email=self.email('inter'), password_hash='hash', now=now)
        with self.driver.session(database=settings.neo4j_database) as session:
            game = session.run("MATCH (g:Game) RETURN g.id AS id, g.title AS title ORDER BY g.id LIMIT 1").single()
        if game is None:
            self.skipTest('Catálogo de jogos não carregado no Neo4j.')
        gid = game['id']
        self.assertIsNone(self.store.record_view(user_id=ana['id'], game_id='0', now=now))  # fora do catálogo
        self.assertEqual(self.store.record_view(user_id=ana['id'], game_id=gid, now=now)['views'], 1)
        self.assertEqual(self.store.record_view(user_id=ana['id'], game_id=gid, now=now + 5)['views'], 2)
        liked = self.store.set_reaction(user_id=ana['id'], game_id=gid, reaction='liked', now=now + 6)
        self.assertEqual((liked['reaction'], liked['views'], liked['reactedAt'], liked['title']), ('liked', 2, now + 6, game['title']))
        self.store.set_reaction(user_id=ana['id'], game_id=gid, reaction='disliked', now=now + 7)
        items = self.store.list_interactions(ana['id'])
        self.assertEqual([(i['gameId'], i['reaction']) for i in items], [(gid, 'disliked')])
        with self.driver.session(database=settings.neo4j_database) as session:
            count = session.run("MATCH (:User {id: $uid})-[r:INTERACTED]->(:Game {id: $gid}) RETURN count(r) AS n",
                                uid=ana['id'], gid=gid).single()['n']
        self.assertEqual(count, 1)
        # Reação removida de um jogo nunca visto não deixa relação vazia.
        other = self.store.list_interactions(ana['id'])[0]['gameId']
        self.assertEqual(self.store.clear_interactions(ana['id']), 1)
        self.assertEqual(self.store.list_interactions(ana['id']), [])
        self.store.set_reaction(user_id=ana['id'], game_id=other, reaction='liked', now=now)
        self.store.set_reaction(user_id=ana['id'], game_id=other, reaction=None, now=now)
        self.assertEqual(self.store.list_interactions(ana['id']), [])

    def test_wishlist_survives_clearing_history(self):
        now = int(time.time())
        ana = self.store.create_user(name='Ana', email=self.email('wish'), password_hash='hash', now=now)
        with self.driver.session(database=settings.neo4j_database) as session:
            rows = session.run("MATCH (g:Game) RETURN g.id AS id ORDER BY g.id LIMIT 2").data()
        if len(rows) < 2:
            self.skipTest('Catálogo de jogos não carregado no Neo4j.')
        kept, gone = rows[0]['id'], rows[1]['id']
        saved = self.store.set_wishlist(user_id=ana['id'], game_id=kept, saved=True, now=now)
        self.assertEqual((saved['wishlistedAt'], saved['views']), (now, 0))
        self.assertEqual(self.store.set_wishlist(user_id=ana['id'], game_id=kept, saved=True, now=now + 9)['wishlistedAt'], now)
        self.store.record_view(user_id=ana['id'], game_id=kept, now=now + 1)
        self.store.set_reaction(user_id=ana['id'], game_id=kept, reaction='liked', now=now + 2)
        self.store.record_view(user_id=ana['id'], game_id=gone, now=now + 3)
        self.assertEqual(self.store.clear_interactions(ana['id']), 2)
        items = self.store.list_interactions(ana['id'])
        self.assertEqual([(i['gameId'], i['views'], i['reaction'], i['lastViewedAt'], i['wishlistedAt']) for i in items],
                         [(kept, 0, None, None, now)])
        self.assertIsNone(self.store.set_wishlist(user_id=ana['id'], game_id=kept, saved=False, now=now)['wishlistedAt'])
        self.assertEqual(self.store.list_interactions(ana['id']), [])

    def test_delete_user_removes_account_sessions_and_interactions_but_not_games(self):
        now = int(time.time())
        ana = self.store.create_user(name='Ana', email=self.email('delete'), password_hash='hash', now=now)
        bia = self.store.create_user(name='Bia', email=self.email('keep'), password_hash='hash', now=now)
        self.store.create_session(user_id=ana['id'], token_hash=f'del-{self.tag}', now=now, expires_at=now + 60)
        with self.driver.session(database=settings.neo4j_database) as session:
            game = session.run("MATCH (g:Game) RETURN g.id AS id ORDER BY g.id LIMIT 1").single()
        if game is not None:
            for user in (ana, bia):
                self.store.set_reaction(user_id=user['id'], game_id=game['id'], reaction='liked', now=now)
            self.store.set_wishlist(user_id=ana['id'], game_id=game['id'], saved=True, now=now)
        self.assertTrue(self.store.delete_user(ana['id'], now))
        self.assertFalse(self.store.delete_user(ana['id'], now))  # repetir não quebra
        self.assertIsNone(self.store.find_by_email(self.email('delete')))
        self.assertIsNone(self.store.user_for_session(f'del-{self.tag}', now))
        with self.driver.session(database=settings.neo4j_database) as session:
            orphans = session.run("MATCH (s:Session {token_hash: $hash}) RETURN count(s) AS n", hash=f'del-{self.tag}').single()['n']
            still = session.run("MATCH (g:Game {id: $gid}) RETURN count(g) AS n", gid=game['id']).single()['n'] if game else 1
            marks = session.run("MATCH (d:DeletedAccount {id: $id}) RETURN properties(d) AS d", id=ana['id']).data()
            session.run("MATCH (d:DeletedAccount {id: $id}) DELETE d", id=ana['id']).consume()
        self.assertEqual([row['d'] for row in marks], [{'id': ana['id'], 'deleted_at': now}], 'só o código e a data ficam')
        self.assertEqual((orphans, still), (0, 1))
        if game is not None:
            self.assertEqual([i['reaction'] for i in self.store.list_interactions(bia['id'])], ['liked'])

    def test_suggestion_history_dedupes_lists_with_titles_and_goes_away_with_the_account(self):
        from app.services.suggestion_history import snapshot
        now = int(time.time())
        ana = self.store.create_user(name='Ana', email=self.email('hist'), password_hash='hash', now=now)
        with self.driver.session(database=settings.neo4j_database) as session:
            rows = session.run("MATCH (g:Game) RETURN g.id AS id, g.title AS title ORDER BY g.id LIMIT 4").data()
        if len(rows) < 4:
            self.skipTest('Catálogo de jogos não carregado no Neo4j.')
        ids = [row['id'] for row in rows]
        profile = {'genres': ['RPG'], 'themes': ['Fantasia'], 'anchorIds': ids[:3],
                   'hardware': {'cpuId': 'CPU', 'gpuId': 'GPU', 'ramGb': 16, 'os': 'Linux', 'windowsVersion': None}}
        result = {'items': [{'game': {'id': ids[3]}, 'affinity': 70}], 'pending': [], 'excluded': []}
        run = snapshot(profile, result, 'rules_v1', now)
        self.assertEqual(self.store.record_suggestions(user_id=ana['id'], run=run, now=now), 'created')
        self.assertEqual(self.store.record_suggestions(user_id=ana['id'], run=snapshot(profile, result, 'rules_v1', now + 5), now=now + 5), 'seen')
        changed = {'items': [{'game': {'id': ids[3]}, 'affinity': 71}], 'pending': [], 'excluded': []}
        self.assertEqual(self.store.record_suggestions(user_id=ana['id'], run=snapshot(profile, changed, 'rules_v1', now + 9), now=now + 9), 'created')
        history = self.store.list_suggestions(ana['id'])
        self.assertEqual([run['items'][0]['affinity'] for run in history], [71, 70])
        self.assertEqual(history[1]['lastSeenAt'], now + 5)
        self.assertEqual(history[0]['items'][0]['title'], rows[3]['title'])
        self.assertEqual([a['title'] for a in history[0]['anchors']], [row['title'] for row in rows[:3]])
        self.assertEqual(history[0]['hardware'], {'cpuId': 'CPU', 'gpuId': 'GPU', 'ramGb': 16, 'os': 'Linux'})
        self.assertTrue(self.store.delete_user(ana['id'], now))
        with self.driver.session(database=settings.neo4j_database) as session:
            session.run("MATCH (d:DeletedAccount {id: $id}) DELETE d", id=ana['id']).consume()
            left = session.run("MATCH (r:SuggestionRun) WHERE NOT (r)<-[:SUGGESTED]-() RETURN count(r) AS n").single()['n']
        self.assertEqual(left, 0, 'excluir a conta não pode deixar retratos soltos')

    def test_clearing_suggestion_history(self):
        from app.services.suggestion_history import snapshot
        now = int(time.time())
        bia = self.store.create_user(name='Bia', email=self.email('hist2'), password_hash='hash', now=now)
        profile = {'genres': ['RPG'], 'themes': [], 'anchorIds': [], 'hardware': None}
        for index in range(3):
            result = {'items': [{'game': {'id': '1'}, 'affinity': index}], 'pending': [], 'excluded': []}
            self.store.record_suggestions(user_id=bia['id'], run=snapshot(profile, result, 'rules_v1', now + index), now=now + index)
        self.assertEqual(self.store.clear_suggestions(bia['id']), 3)
        self.assertEqual(self.store.list_suggestions(bia['id']), [])


if __name__ == '__main__':
    unittest.main()
