"""Rotas de conta com um repositório em memória no lugar do Neo4j.

Estes testes verificam a lógica HTTP (hash, cookie, sessão, isolamento). A parte
Cypher é verificada em test_users_neo4j.py, que exige um Neo4j real.
"""

import json
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from app import auth_routes
from app.main import app
from app.services.auth import AttemptLimiter
from app.services.users import EmailTaken, account_from, profile_properties
from app.services.suggestion_history import KEEP_RUNS, run_from
from test_catalog import FakeDriver
from test_recommendations import FakeSteam


class MemoryStore:
    """Mesmo contrato de UserStore; guarda tudo em dicionários."""

    def __init__(self):
        self.users, self.sessions, self.error = {}, {}, None
        self.runs: dict[str, list[dict]] = {}  # histórico de sugestões por conta, do mais antigo ao mais recente
        self.failures: dict[str, list[float]] = {}

    def _check(self):
        if self.error:
            raise self.error

    def create_user(self, *, name, email, password_hash, now):
        self._check()
        if any(user['email'] == email for user in self.users.values()):
            raise EmailTaken(email)
        user = {'id': f'u{len(self.users) + 1}', 'name': name, 'email': email, 'password_hash': password_hash,
                'genres': [], 'themes': [], 'anchor_ids': [], 'adult_declared_at': now}
        self.users[user['id']] = user
        return dict(user)

    def find_by_email(self, email):
        self._check()
        return next((dict(user) for user in self.users.values() if user['email'] == email), None)

    def create_session(self, *, user_id, token_hash, now, expires_at):
        self._check()
        self.sessions[token_hash] = (user_id, expires_at)

    def user_for_session(self, token_hash, now):
        self._check()
        found = self.sessions.get(token_hash)
        return dict(self.users[found[0]]) if found and found[1] > now else None

    def delete_session(self, token_hash):
        self._check()
        self.sessions.pop(token_hash, None)

    def set_password(self, *, user_id, password_hash, keep_token_hash, now):
        self._check()
        self.users[user_id]['password_hash'] = password_hash
        self.sessions = {key: value for key, value in self.sessions.items()
                         if value[0] != user_id or key == keep_token_hash}

    def set_email(self, *, user_id, email):
        self._check()
        if any(user['email'] == email and key != user_id for key, user in self.users.items()):
            raise EmailTaken(email)
        self.users[user_id]['email'] = email

    def list_sessions(self, user_id, now):
        self._check()
        return [{'createdAt': 0, 'expiresAt': expires} for owner, expires in self.sessions.values() if owner == user_id and expires > now]

    def list_interactions(self, user_id):
        self._check()
        return []

    def delete_user(self, user_id, now):
        self._check()
        self.sessions = {key: value for key, value in self.sessions.items() if value[0] != user_id}
        self.runs.pop(user_id, None)
        return self.users.pop(user_id, None) is not None

    def record_suggestions(self, *, user_id, run, now):
        self._check()
        runs = self.runs.setdefault(user_id, [])
        if runs and runs[-1]['signature'] == run['signature']:
            runs[-1]['last_seen_at'] = now
            return 'seen'
        runs.append({**run, 'id': f'r{sum(len(items) for items in self.runs.values()) + 1}'})
        del runs[:-KEEP_RUNS]
        return 'created'

    def list_suggestions(self, user_id):
        self._check()
        titles = getattr(self, 'known', {})
        return [run_from(run, titles) for run in reversed(self.runs.get(user_id, []))]

    def clear_suggestions(self, user_id):
        self._check()
        return len(self.runs.pop(user_id, []))

    def take_attempt(self, *, key, now, since, limit):
        self._check()
        recent = [moment for moment in self.failures.get(key, []) if moment > since]
        self.failures[key] = recent + [now] if len(recent) < limit else recent
        return len(recent) < limit

    def release_attempt(self, *, key, moment):
        self._check()
        self.failures[key] = [kept for kept in self.failures.get(key, []) if kept != moment]

    def clear_failures(self, *, key):
        self._check()
        self.failures.pop(key, None)

    def update_profile(self, *, user_id, changes, now):
        self._check()
        user = self.users[user_id]
        for key, value in profile_properties(changes).items():
            if value is None:
                user.pop(key, None)
            else:
                user[key] = value
        return dict(user)


HARDWARE = {'cpuId': 'AMD Ryzen 5 3600', 'gpuId': 'NVIDIA GeForce RTX 5070 12GB', 'ramGb': 16,
            'os': 'Windows', 'windowsVersion': '11'}
CREDENTIALS = {'name': 'Ana', 'email': 'ana@example.invalid', 'password': 'senha-de-teste-1', 'adult': True}


class AuthApiTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        patches = [patch('app.main.GraphDatabase.driver', return_value=FakeDriver()),
                   patch('app.main.SteamClient', return_value=FakeSteam())]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.clients = []
        self.client = self.new_client()

    def new_client(self):
        client = TestClient(app)
        client.__enter__()
        app.state.user_store = self.store
        self.clients.append(client)
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def register(self, client=None, **overrides):
        return (client or self.client).post('/api/auth/register', json={**CREDENTIALS, **overrides})

    def test_invalid_form_does_not_send_the_password_back(self):
        for path, body in (('/api/auth/register', {'name': 'T', 'email': 'a@example.invalid', 'password': 'curta', 'adult': True}),
                           ('/api/auth/login', {'email': 'x', 'password': 'segredo-digitado', 'extra': 1})):
            response = self.client.post(path, json=body)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(body['password'], response.text)
            self.assertEqual({key for error in response.json()['detail'] for key in error}, {'type', 'loc', 'msg'})

    def test_register_requires_the_declaration_of_being_an_adult(self):
        for refused in (False, None, 'true', 1):
            self.assertEqual(self.register(adult=refused).status_code, 422, refused)
        missing = {key: value for key, value in CREDENTIALS.items() if key != 'adult'}
        self.assertEqual(self.client.post('/api/auth/register', json=missing).status_code, 422)
        self.assertEqual(self.store.users, {})
        body = self.register().json()
        self.assertAlmostEqual(self.store.users[body['id']]['adult_declared_at'], time.time(), delta=5)

    def test_register_hashes_password_and_sets_http_only_session_cookie(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertNotIn('email', body)  # o e-mail só sai por /me/account
        self.assertEqual(self.client.get('/api/me/account').json(), {'email': 'ana@example.invalid'})
        self.assertNotIn('password', response.text.lower().replace('"password"', ''))
        self.assertEqual(body['hardware'], None)
        stored = self.store.users[body['id']]['password_hash']
        self.assertTrue(stored.startswith('$argon2'))
        self.assertNotIn(CREDENTIALS['password'], stored)
        cookie = response.headers['set-cookie']
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=lax', cookie)
        token = self.client.cookies.get(auth_routes.COOKIE)
        self.assertTrue(token)
        self.assertNotIn(token, self.store.sessions)  # o banco guarda só o digest
        self.assertEqual(self.client.get('/api/auth/me').json()['id'], body['id'])

    def test_register_validates_and_rejects_duplicate_email_ignoring_case(self):
        self.assertEqual(self.register(password='curta').status_code, 422)
        self.assertEqual(self.register(email='sem-arroba').status_code, 422)
        self.assertEqual(self.register(extra='x').status_code, 422)
        self.assertEqual(self.register(email='  ANA@Example.Invalid ').status_code, 201)
        other = self.new_client()
        duplicate = self.register(other)
        self.assertEqual(duplicate.status_code, 409)
        self.assertNotIn(auth_routes.COOKIE, other.cookies)

    def test_login_logout_and_generic_error(self):
        self.register()
        fresh = self.new_client()
        wrong = fresh.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': 'errada-errada'})
        unknown = fresh.post('/api/auth/login', json={'email': 'ninguem@example.invalid', 'password': 'errada-errada'})
        self.assertEqual((wrong.status_code, unknown.status_code), (401, 401))
        self.assertEqual(wrong.json(), unknown.json())
        self.assertEqual(fresh.get('/api/auth/me').status_code, 401)
        self.assertEqual(fresh.get('/api/me/account').status_code, 401)
        ok = fresh.post('/api/auth/login', json={'email': 'ANA@example.invalid', 'password': CREDENTIALS['password']})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(fresh.get('/api/auth/me').status_code, 200)
        self.assertEqual(fresh.post('/api/auth/logout').status_code, 200)
        self.assertEqual(fresh.get('/api/auth/me').status_code, 401)
        self.assertEqual(len(self.store.sessions), 1)  # a sessão do cadastro continua

    def test_logout_revokes_server_side_even_if_cookie_is_replayed(self):
        self.register()
        token = self.client.cookies.get(auth_routes.COOKIE)
        self.client.post('/api/auth/logout')
        replay = self.new_client()
        replay.cookies.set(auth_routes.COOKIE, token)
        self.assertEqual(replay.get('/api/auth/me').status_code, 401)

    def test_expired_session_is_rejected(self):
        self.register()
        key = next(iter(self.store.sessions))
        user_id, _ = self.store.sessions[key]
        self.store.sessions[key] = (user_id, int(time.time()) - 1)
        self.assertEqual(self.client.get('/api/auth/me').status_code, 401)

    def test_login_is_throttled_after_repeated_failures(self):
        self.register()
        fresh = self.new_client()
        payload = {'email': CREDENTIALS['email'], 'password': 'errada-errada'}
        codes = [fresh.post('/api/auth/login', json=payload).status_code for _ in range(7)]
        self.assertEqual(codes, [401] * 5 + [429] * 2)
        right = fresh.post('/api/auth/login', json={**payload, 'password': CREDENTIALS['password']})
        self.assertEqual(right.status_code, 429)
        # A contagem fica no repositório de contas, só com o hash da chave (sem e-mail nem IP).
        self.assertEqual(sorted(len(times) for times in self.store.failures.values()), [1, 5, 5],
                         'um cadastro e cinco falhas de login, contadas pela conta e pelo endereço')
        self.assertNotIn('testclient', json.dumps(self.store.failures))
        self.assertNotIn(CREDENTIALS['email'], json.dumps(self.store.failures))

    def test_account_creation_is_limited_by_address_not_by_email(self):
        def create(client, number):
            return client.post('/api/auth/register', json={**CREDENTIALS, 'email': f'p{number}@example.invalid'}).status_code
        with patch.object(auth_routes, 'register_limiter', AttemptLimiter(limit=3, window_seconds=3600)):
            self.assertEqual([create(self.new_client(), number) for number in range(5)], [201] * 3 + [429] * 2)
            self.assertEqual(len(self.store.users), 3)
            other = TestClient(app, client=('203.0.113.9', 5000))
            self.assertEqual(create(other, 9), 201)
            # Quem já tem conta continua entrando.
            login = self.new_client().post('/api/auth/login', json={'email': 'p0@example.invalid', 'password': CREDENTIALS['password']})
            self.assertEqual(login.status_code, 200)

    def test_account_creation_limit_fits_a_classroom_on_one_connection(self):
        self.assertGreaterEqual(auth_routes.register_limiter.limit, 30)
        self.assertEqual(auth_routes.register_limiter.window, 3600)

    def test_login_limit_is_shared_by_every_api_process(self):
        # Cada processo da API tem seu próprio AttemptLimiter; todos usam o mesmo repositório.
        processes = [AttemptLimiter(), AttemptLimiter(), AttemptLimiter(), AttemptLimiter()]
        key = 'login:203.0.113.7:ana@example.invalid'
        for attempt in range(5):
            self.assertTrue(processes[attempt % 4].take(self.store, key))
        self.assertFalse(any(process.take(self.store, key) for process in processes))
        processes[2].reset(self.store, key)
        self.assertTrue(processes[0].take(self.store, key))

    def test_login_limit_forgets_failures_outside_the_window(self):
        limiter = AttemptLimiter(limit=2, window_seconds=60)
        key = 'login:203.0.113.8:bia@example.invalid'
        with patch('app.services.auth.time.time', return_value=1_000.0):
            self.assertTrue(limiter.take(self.store, key))
            self.assertTrue(limiter.take(self.store, key))
        with patch('app.services.auth.time.time', return_value=1_059.0):
            self.assertFalse(limiter.take(self.store, key), 'insistir durante o bloqueio não conta')
        with patch('app.services.auth.time.time', return_value=1_061.0):
            self.assertTrue(limiter.take(self.store, key))

    def test_attempt_is_counted_before_the_password_is_checked(self):
        # Contar só depois deixava dezenas de senhas simultâneas passarem antes da primeira falha ser gravada.
        self.register()
        self.store.failures.clear()
        seen = []
        def check(_hash, _password):
            seen.append(sorted(len(times) for times in self.store.failures.values()))
            return False
        with patch.object(auth_routes, 'verify_password', side_effect=check):
            self.client.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': 'errada-errada'})
            self.client.post('/api/auth/password', json={'current': 'errada-errada', 'next': 'nova-senha-123'})
            self.client.request('DELETE', '/api/me/account', json={'password': 'errada-errada'})
        self.assertEqual(seen, [[1, 1], [1, 1, 1], [1, 1, 1, 1]])

    def test_one_password_against_many_accounts_is_limited_by_address(self):
        self.register()
        def enter(client, email, password='errada-errada'):
            return client.post('/api/auth/login', json={'email': email, 'password': password}).status_code
        with patch.object(auth_routes, 'login_address_limiter', AttemptLimiter(limit=3, window_seconds=600)):
            fresh = self.new_client()
            # Quem acerta não gasta a cota da turma.
            self.assertEqual([enter(fresh, CREDENTIALS['email'], CREDENTIALS['password']) for _ in range(5)], [200] * 5)
            self.assertEqual([enter(fresh, f'alvo{number}@example.invalid') for number in range(5)], [401] * 3 + [429] * 2)
            self.assertEqual(enter(TestClient(app, client=('203.0.113.9', 5000)), 'alvo9@example.invalid'), 401)

    def test_login_limit_by_address_fits_a_classroom(self):
        self.assertGreaterEqual(auth_routes.login_address_limiter.limit, 40)

    def test_obvious_passwords_are_refused_when_created_or_changed(self):
        for password in ('12345678', '25121998', 'password', 'Password123', 'Senha@123', 'P@ssw0rd!', 'qwertyuiop', 'aaaaaaaa',
                         'abababab', 'flamengo10', 'gamecompass', 'ana@example.invalid', 'anaclaudia1'):
            refused = self.register(email='anaclaudia@example.invalid' if password == 'anaclaudia1' else CREDENTIALS['email'],
                                    password=password)
            self.assertEqual(refused.status_code, 422, password)
            self.assertIn('fácil de adivinhar', refused.json()['detail'], password)
        self.assertFalse(self.store.users)
        for number, password in enumerate(('senha-de-teste-1', 'cavalo correto bateria', 'x7Kq-29fLz')):
            self.assertEqual(self.register(self.new_client(), email=f'p{number}@example.invalid', password=password).status_code, 201, password)
        self.register()
        changed = self.client.post('/api/auth/password', json={'current': CREDENTIALS['password'], 'next': 'senha123'})
        self.assertEqual(changed.status_code, 422)

    def test_names_need_visible_text_without_hidden_characters(self):
        for name in ('x\x00y', 'Ana\u202egpj.exe', 'a\nb', 'Ana\u200b', '\u200d\u200d', '\u2066ab'):
            self.assertEqual(self.register(name=name).status_code, 422, ascii(name))
        self.assertEqual(self.register(email='a\x00b@example.invalid').status_code, 422)
        self.assertEqual(self.register(name='João 👩\u200d💻').status_code, 201)
        self.assertEqual(self.client.patch('/api/me/profile', json={'genres': ['RPG\x00']}).status_code, 422)

    def test_avatar_is_one_of_the_characters_and_null_goes_back_to_default(self):
        self.register()
        self.assertIsNone(self.client.get('/api/auth/me').json()['avatar'])
        chosen = self.client.patch('/api/me/profile', json={'avatar': 'mago'})
        self.assertEqual(chosen.json()['avatar'], 'mago')
        self.assertEqual(self.client.get('/api/auth/me').json()['avatar'], 'mago')
        self.assertEqual(self.client.patch('/api/me/profile', json={'avatar': 'dragao'}).status_code, 422)
        self.assertEqual(self.client.patch('/api/me/profile', json={'genres': ['RPG']}).json()['avatar'], 'mago')
        self.assertIsNone(self.client.patch('/api/me/profile', json={'avatar': None}).json()['avatar'])

    def test_profile_requires_session_and_persists_partial_updates(self):
        self.assertEqual(self.new_client().patch('/api/me/profile', json={'genres': ['RPG']}).status_code, 401)
        self.register()
        first = self.client.patch('/api/me/profile', json={'genres': ['RPG', 'RPG', 'Aventura'], 'themes': ['Fantasia']})
        self.assertEqual(first.json()['genres'], ['RPG', 'Aventura'])
        hardware = self.client.patch('/api/me/profile', json={'hardware': HARDWARE, 'anchorIds': ['101', '102', '103']})
        self.assertEqual(hardware.json()['hardware'], HARDWARE)
        name_only = self.client.patch('/api/me/profile', json={'name': 'Ana Maria'}).json()
        self.assertEqual((name_only['genres'], name_only['themes'], name_only['hardware']),
                         (['RPG', 'Aventura'], ['Fantasia'], HARDWARE))
        self.assertEqual(name_only['anchorIds'], ['101', '102', '103'])
        again = self.new_client()  # outro navegador/dispositivo
        again.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']})
        self.assertEqual(again.get('/api/auth/me').json(), name_only)
        cleared = self.client.patch('/api/me/profile', json={'hardware': None, 'genres': []}).json()
        self.assertIsNone(cleared['hardware'])
        self.assertEqual(cleared['genres'], [])
        self.assertEqual(cleared['anchorIds'], ['101', '102', '103'])

    def test_profile_rejects_forged_fields_and_invalid_values(self):
        self.register()
        for body in ({'id': 'u9'}, {'email': 'x@example.invalid'}, {'password_hash': 'x'}, {'name': None},
                     {'anchorIds': ['1', '2', '3', '4']}, {'anchorIds': ['abc']},
                     {'hardware': {**HARDWARE, 'os': 'BeOS'}}, {'hardware': {**HARDWARE, 'extra': 1}},
                     {'genres': [''] }, {'genres': ['x'] * 21}):
            self.assertEqual(self.client.patch('/api/me/profile', json=body).status_code, 422, body)

    def test_two_accounts_are_isolated(self):
        self.register()
        self.client.patch('/api/me/profile', json={'genres': ['RPG'], 'hardware': HARDWARE, 'anchorIds': ['101']})
        other = self.new_client()
        self.register(other, name='Bia', email='bia@example.invalid')
        mine = other.get('/api/auth/me').json()
        self.assertEqual((mine['name'], mine['genres'], mine['hardware'], mine['anchorIds']), ('Bia', [], None, []))
        other.patch('/api/me/profile', json={'genres': ['Puzzle']})
        self.assertEqual(self.client.get('/api/auth/me').json()['genres'], ['RPG'])
        self.assertEqual(self.client.get('/api/auth/me').json()['hardware'], HARDWARE)

    def test_change_password_checks_current_and_revokes_other_sessions(self):
        self.register()
        other = self.new_client()
        other.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']})
        self.assertEqual(other.get('/api/auth/me').status_code, 200)
        bad = self.client.post('/api/auth/password', json={'current': 'errada-errada', 'next': 'nova-senha-123'})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.post('/api/auth/password', json={'current': CREDENTIALS['password'], 'next': 'curta'}).status_code, 422)
        done = self.client.post('/api/auth/password', json={'current': CREDENTIALS['password'], 'next': 'nova-senha-123'})
        self.assertEqual(done.status_code, 200)
        self.assertEqual(self.client.get('/api/auth/me').status_code, 200)
        self.assertEqual(other.get('/api/auth/me').status_code, 401)
        fresh = self.new_client()
        self.assertEqual(fresh.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']}).status_code, 401)
        self.assertEqual(fresh.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': 'nova-senha-123'}).status_code, 200)

    def test_delete_account_needs_the_password_and_ends_every_session(self):
        self.register()
        self.register(self.new_client(), email='bia@example.invalid')  # outra conta não pode ser afetada
        other = self.new_client()
        other.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']})
        self.assertEqual(self.client.request('DELETE', '/api/me/account', json={}).status_code, 422)
        wrong = self.client.request('DELETE', '/api/me/account', json={'password': 'errada-errada'})
        self.assertEqual((wrong.status_code, wrong.json()['detail']), (400, 'A senha não confere.'))
        self.assertEqual(len(self.store.users), 2)
        done = self.client.request('DELETE', '/api/me/account', json={'password': CREDENTIALS['password']})
        self.assertEqual(done.status_code, 200)
        self.assertIn('gc_session=""', done.headers['set-cookie'])
        self.assertEqual([user['email'] for user in self.store.users.values()], ['bia@example.invalid'])
        # Todas as sessões da conta acabam, inclusive em outro navegador, e o login deixa de funcionar.
        self.assertEqual(other.get('/api/auth/me').status_code, 401)
        fresh = self.new_client()
        self.assertEqual(fresh.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']}).status_code, 401)
        # O mesmo e-mail pode criar uma conta nova, vazia.
        self.assertEqual(self.register(fresh).status_code, 201)

    def test_email_changes_with_the_password_and_becomes_the_login(self):
        self.register()
        self.register(self.new_client(), email='bia@example.invalid')
        change = lambda **body: self.client.post('/api/me/email', json={'email': 'nova@example.invalid', 'password': CREDENTIALS['password'], **body})
        self.assertEqual(self.new_client().post('/api/me/email', json={'email': 'x@example.invalid', 'password': 'x'}).status_code, 401)
        self.assertEqual(change(email='sem-arroba').status_code, 422)
        wrong = change(password='errada-errada')
        self.assertEqual((wrong.status_code, wrong.json()['detail']), (400, 'A senha não confere.'))
        self.assertEqual(change(email='BIA@example.invalid').status_code, 409)
        self.assertEqual(self.client.get('/api/me/account').json()['email'], CREDENTIALS['email'])
        done = change(email=' Nova@Example.invalid ')
        self.assertEqual((done.status_code, done.json()), (200, {'email': 'nova@example.invalid'}))
        enter = lambda email: self.new_client().post('/api/auth/login', json={'email': email, 'password': CREDENTIALS['password']}).status_code
        self.assertEqual([enter('nova@example.invalid'), enter(CREDENTIALS['email'])], [200, 401])

    def test_email_change_cannot_be_used_to_guess_the_password_or_to_find_accounts(self):
        self.register()
        body = {'email': 'nova@example.invalid', 'password': 'errada-errada'}
        codes = [self.client.post('/api/me/email', json=body).status_code for _ in range(6)]
        self.assertEqual(codes, [400] * 5 + [429])
        other = self.new_client()
        self.register(other, email='caio@example.invalid')
        with patch.object(auth_routes, 'register_limiter', AttemptLimiter(limit=4, window_seconds=3600)):
            # Dois cadastros já contaram neste endereço; testar e-mails pela troca usa a mesma cota.
            found = [other.post('/api/me/email', json={'email': CREDENTIALS['email'], 'password': CREDENTIALS['password']}).status_code for _ in range(3)]
        self.assertEqual(found, [409, 409, 429])

    def test_export_has_everything_about_the_account_and_no_secret(self):
        self.assertEqual(self.client.get('/api/me/export').status_code, 401)
        self.register()
        self.client.patch('/api/me/profile', json={'genres': ['RPG'], 'hardware': HARDWARE})
        response = self.client.get('/api/me/export')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {'exportedAt', 'account', 'profile', 'interactions', 'suggestions', 'sessions'})
        self.assertEqual((data['account']['name'], data['account']['email']), ('Ana', CREDENTIALS['email']))
        self.assertRegex(data['account']['adultDeclaredAt'], r'^\d{4}-\d\d-\d\dT[\d:]+\+00:00$')
        self.assertEqual((data['profile']['genres'], data['profile']['hardware']), (['RPG'], HARDWARE))
        self.assertEqual(len(data['sessions']), 1)
        stored = next(iter(self.store.users.values()))
        for secret in (stored['password_hash'], *self.store.sessions, self.client.cookies.get(auth_routes.COOKIE)):
            self.assertNotIn(secret, response.text)

    def test_delete_account_requires_a_session_and_same_origin(self):
        self.assertEqual(self.client.request('DELETE', '/api/me/account', json={'password': 'x'}).status_code, 401)
        self.register()
        forged = self.client.request('DELETE', '/api/me/account', json={'password': CREDENTIALS['password']},
                                     headers={'Origin': 'https://evil.example'})
        self.assertEqual(forged.status_code, 403)
        self.assertEqual(len(self.store.users), 1)

    def test_delete_account_limits_wrong_password_attempts(self):
        self.register()
        for _ in range(auth_routes.limiter.limit):
            self.client.request('DELETE', '/api/me/account', json={'password': 'errada-errada'})
        blocked = self.client.request('DELETE', '/api/me/account', json={'password': CREDENTIALS['password']})
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(len(self.store.users), 1)

    def test_cross_site_writes_are_blocked_but_known_origins_work(self):
        evil = self.client.post('/api/auth/register', json=CREDENTIALS, headers={'Origin': 'https://evil.example'})
        self.assertEqual(evil.status_code, 403)
        self.assertFalse(self.store.users)
        good = self.client.post('/api/auth/register', json=CREDENTIALS, headers={'Origin': 'http://localhost:5173'})
        self.assertEqual(good.status_code, 201)
        forged = self.client.patch('/api/me/profile', json={'genres': ['RPG']}, headers={'Origin': 'https://evil.example'})
        self.assertEqual(forged.status_code, 403)
        self.assertEqual(self.client.get('/api/auth/me', headers={'Origin': 'https://evil.example'}).status_code, 200)

    def test_database_failure_is_reported_not_hidden(self):
        self.register()
        self.store.error = ServiceUnavailable('indisponível')
        for call in (lambda: self.client.get('/api/auth/me'),
                     lambda: self.client.patch('/api/me/profile', json={'genres': ['RPG']}),
                     lambda: self.client.post('/api/auth/login', json={'email': CREDENTIALS['email'], 'password': 'qualquer-coisa'}),
                     lambda: self.client.post('/api/auth/logout')):
            self.assertEqual(call().status_code, 503)

    def test_seed_demo_creates_then_updates_without_touching_profile(self):
        from app.seed_demo import seed
        from app.services.auth import verify_password
        self.assertEqual(seed(self.store, name='Demo', email=' Demo@Example.invalid ', password='senha-demo-1'), 'criada')
        user = self.store.find_by_email('demo@example.invalid')
        self.assertTrue(verify_password(user['password_hash'], 'senha-demo-1'))
        self.store.update_profile(user_id=user['id'], changes={'genres': ['RPG']}, now=0)
        self.assertEqual(seed(self.store, name='Demo', email='demo@example.invalid', password='senha-demo-2'), 'atualizada')
        again = self.store.find_by_email('demo@example.invalid')
        self.assertTrue(verify_password(again['password_hash'], 'senha-demo-2'))
        self.assertFalse(verify_password(again['password_hash'], 'senha-demo-1'))
        self.assertEqual(again['genres'], ['RPG'])
        self.assertEqual(len(self.store.users), 1)
        with self.assertRaises(Exception):
            seed(self.store, name='Demo', email='demo@example.invalid', password='curta')

    def test_account_shape_never_exposes_hash_or_internal_properties(self):
        shape = account_from({'id': 'u1', 'name': 'A', 'email': 'a@example.invalid', 'password_hash': 'segredo',
                              'hw_cpu': 'C', 'hw_gpu': 'G', 'hw_ram_gb': 8, 'hw_os': 'Linux', 'created_at': 1})
        self.assertEqual(set(shape), {'id', 'name', 'genres', 'themes', 'anchorIds', 'hardware', 'avatar'})
        self.assertEqual(shape['hardware'], {'cpuId': 'C', 'gpuId': 'G', 'ramGb': 8, 'os': 'Linux'})


if __name__ == '__main__':
    unittest.main()
