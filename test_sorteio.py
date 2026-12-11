import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app as service
import sorteio as mod

CONTA = {
    'id': '1',
    'username': 'lakrayaprod',
    'pinned_tweet_id': '200',
    'public_metrics': {'followers_count': 9},
}


def reply(pid, author, mentions, parent='100', created='2025-01-01T10:00:00.000Z'):
    return {
        'id': pid,
        'author_id': author,
        'text': '...',
        'created_at': created,
        'referenced_tweets': [{'type': 'replied_to', 'id': parent}],
        'entities': {'mentions': [{'username': m} for m in mentions]},
    }


class FakeX:
    """Simula os endpoints usados pelo sorteio."""

    def __init__(self, likers, reposters, following, like_count=None, retweet_count=None):
        self.likers, self.reposters, self.following = likers, reposters, following
        self.like_count = len(likers) if like_count is None else like_count
        self.retweet_count = len(reposters) if retweet_count is None else retweet_count
        self.calls = []
        self.status = {}
        self.auth = {}
        self.login_como = 'lakrayaprod'

    def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        self.auth.setdefault(path, request.headers.get('authorization'))
        if path == '/2/oauth2/token':
            self.token_body = request.content.decode()
            return httpx.Response(200, json={'access_token': 'user-token', 'expires_in': 7200})
        if path == '/2/users/me':
            return httpx.Response(200, json={'data': {'id': '1', 'username': self.login_como}})
        for prefix, status in self.status.items():
            if path.startswith(prefix):
                return httpx.Response(status, headers={'x-rate-limit-reset': '9999999999'})
        if path == '/2/users/by/username/lakrayaprod':
            return httpx.Response(200, json={'data': CONTA})
        if path == '/2/tweets':
            return httpx.Response(
                200,
                json={
                    'data': [
                        {
                            'id': '100',
                            'author_id': '1',
                            'created_at': '2026-11-17T22:35:00.000Z',
                            'public_metrics': {'like_count': self.like_count},
                        },
                        {
                            'id': '200',
                            'author_id': '1',
                            'public_metrics': {'retweet_count': self.retweet_count},
                        },
                    ]
                },
            )
        if path == '/2/tweets/search/recent':
            self.query = request.url.params['query']
            users = [
                {'id': u, 'username': f'user{u}'} for u in ('1', '10', '11', '12', '13', '14', '15')
            ]
            return httpx.Response(
                200,
                json={
                    'data': [
                        reply('500', '10', ['lakrayaprod', 'amiga']),
                        reply('508', '10', ['lakrayaprod', 'prima']),
                        reply('509', '10', ['lakrayaprod', 'AMIGA', 'Prima']),
                        reply('501', '11', ['lakrayaprod']),
                        reply('502', '12', ['lakrayaprod', 'user12']),
                        reply('503', '13', ['user10', 'outra'], parent='500'),
                        reply('504', '1', ['lakrayaprod', 'x']),
                        reply('505', '14', ['lakrayaprod', 'Amigo']),
                        reply('506', '11', ['lakrayaprod', 'amigo2']),
                        reply(
                            '507',
                            '15',
                            ['lakrayaprod', 'tarde'],
                            created='2099-01-01T00:00:00.000Z',
                        ),
                    ],
                    'includes': {'users': users},
                },
            )
        if path.endswith('/liking_users'):
            return self.page(request, self.likers)
        if path.endswith('/retweeted_by'):
            return self.page(request, self.reposters)
        if path.endswith('/following'):
            uid = path.split('/')[3]
            return self.page(request, self.following.get(uid, []))
        return httpx.Response(404)

    @staticmethod
    def page(request, ids):
        start = int(request.url.params.get('pagination_token', 0))
        size = int(request.url.params.get('max_results', 100))
        chunk = ids[start : start + size]
        meta = {'next_token': str(start + size)} if start + size < len(ids) else {}
        return httpx.Response(200, json={'data': [{'id': i} for i in chunk], 'meta': meta})


class SorteioTests(unittest.TestCase):
    def setUp(self):
        mod.sorteio.reset_config()
        mod.login.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(mod, 'RESULTADOS_DIR', Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_client(self, fake, steps):
        real = httpx.AsyncClient

        def factory(*args, **kwargs):
            kwargs['transport'] = httpx.MockTransport(fake)
            return real(*args, **kwargs)

        async def idle():
            await asyncio.Event().wait()

        env = {
            'APP_MODE': 'live',
            'X_BEARER_TOKEN': 'fake',
            'WEBHOOK_TELAO': '',
            'X_CLIENT_ID': 'cid',
        }
        with (
            patch.dict(os.environ, env),
            patch.object(service, 'polling', idle),
            patch.object(mod.httpx, 'AsyncClient', factory),
            TestClient(service.app) as client,
        ):
            return steps(client)

    def entrar(self, client):
        r = client.get('/sorteio/login', follow_redirects=False)
        state = httpx.URL(r.headers['location']).params['state']
        r = client.get(
            '/sorteio/callback', params={'state': state, 'code': 'abc'}, follow_redirects=False
        )
        self.assertIn('login=ok', r.headers['location'])

    def configurar(self, client, ganhadores=1):
        r = client.post(
            '/sorteio/configurar',
            json={
                'post': 'https://x.com/lakrayaprod/status/100?s=20',
                'perfil': 'https://x.com/lakrayaprod',
                'post_fixado': 'https://x.com/lakrayaprod/status/200',
                'ganhadores': ganhadores,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_link_parsing(self):
        self.assertEqual(
            mod.extrair_post_id(
                'https://x.com/lakrayaprod/status/2122820829142749434?a=ucY0umyIiywzMLaZNSo&s=20'
            ),
            '2122820829142749434',
        )
        self.assertEqual(mod.extrair_usuario('https://x.com/lakrayaprod'), 'lakrayaprod')
        self.assertEqual(mod.extrair_usuario('@lakrayaprod'), 'lakrayaprod')
        with self.assertRaises(ValueError):
            mod.extrair_post_id('https://x.com/lakrayaprod')

    def test_collect_filters_eligible_comments(self):
        fake = FakeX([], [], {})

        def steps(client):
            self.configurar(client)
            return client.post('/sorteio/participantes').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(fake.query, 'conversation_id:100 is:reply')
        por_id = {p['user']['id']: p for p in estado['participantes']}
        self.assertEqual(set(por_id), {'10', '11', '12', '14', '15'})
        self.assertEqual(por_id['10']['marcacoes'], ['amiga', 'prima'])
        self.assertEqual(len(por_id['10']['validos']), 3)
        self.assertEqual(mod.chances(por_id['10'], mod.datetime.now(mod.timezone.utc)), 2)
        self.assertEqual(len(por_id['11']['validos']), 1)
        self.assertEqual(por_id['11']['marcacoes'], ['amigo2'])
        self.assertEqual(por_id['11']['comentarios'], 2)
        self.assertEqual(por_id['12']['marcacoes'], [])
        self.assertEqual(estado['total_elegiveis'], 4)
        self.assertEqual(estado['ignorados'], {'respostas_a_comentarios': 1, 'da_propria_conta': 1})
        self.assertTrue(any('7 dias' in a for a in estado['avisos']))

    def test_draw_skips_rule_breakers_and_is_reproducible(self):
        fake = FakeX(
            likers=['10', '14', '99'],
            reposters=['10', '11', '14'],
            following={'10': ['5', '1'], '14': ['5']},
        )

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            client.post('/sorteio/participantes')
            self.assertEqual(client.post('/sorteio/iniciar').status_code, 200)
            return client.post('/sorteio/proximo').json()

        estado = self.run_client(fake, steps)
        self.assertEqual([g['user']['id'] for g in estado['ganhadores']], ['10'])
        self.assertTrue(all(r['ok'] for r in estado['ganhadores'][0]['regras']))
        for d in estado['desclassificados']:
            self.assertIn(False, [r['ok'] for r in d['regras']])
        self.assertEqual(estado['ganhadores'][0]['chances'], 2)
        self.assertEqual(estado['total_chances'], 4)
        ordem = mod.ordem_ponderada([('10', 2), ('11', 1), ('14', 1)], estado['semente'])
        conferidos = [d['user']['id'] for d in estado['desclassificados']] + ['10']
        self.assertEqual(conferidos, ordem[: len(conferidos)])
        self.assertEqual(fake.calls.count('/2/tweets/100/liking_users'), 1)
        self.assertEqual(fake.auth['/2/tweets/100/liking_users'], 'Bearer user-token')
        self.assertEqual(fake.auth['/2/tweets/200/retweeted_by'], 'Bearer fake')
        self.assertNotIn('user-token', str(estado))
        salvo = list(Path(self.tmp.name).glob('sorteio-*.json'))
        self.assertEqual(len(salvo), 1)

    def test_one_click_draws_all_configured_winners(self):
        fake = FakeX(
            likers=['10', '11', '14'],
            reposters=['10', '11', '14'],
            following={u: ['1'] for u in ('10', '11', '14')},
        )

        def steps(client):
            self.configurar(client, ganhadores=3)
            self.entrar(client)
            client.post('/sorteio/iniciar')
            return client.post('/sorteio/proximo').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(sorted(g['user']['id'] for g in estado['ganhadores']), ['10', '11', '14'])
        self.assertIn('3 de 3 ganhadores', estado['mensagem'])

    def test_more_valid_comments_more_chances(self):
        primeiros = [mod.ordem_ponderada([('a', 1), ('b', 3)], str(i))[0] for i in range(4000)]
        self.assertAlmostEqual(primeiros.count('b') / len(primeiros), 0.75, delta=0.03)
        self.assertEqual(
            mod.ordem_ponderada([('a', 1), ('b', 3)], 'x'),
            mod.ordem_ponderada([('a', 1), ('b', 3)], 'x'),
        )

    def test_forbidden_likes_list_is_not_requested_again(self):
        fake = FakeX(
            likers=[],
            reposters=['10', '11', '14'],
            following={u: ['1'] for u in ('10', '11', '14')},
        )
        fake.status = {'/2/tweets/100/liking_users': 403}

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            client.post('/sorteio/iniciar')
            for _ in range(3):
                r = client.post('/sorteio/proximo')
                self.assertEqual(r.status_code, 502)
                self.assertIn('403', r.json()['detail'])
            return client.get('/sorteio/estado').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(fake.calls.count('/2/tweets/100/liking_users'), 1)
        self.assertTrue(estado['curtidas']['bloqueada'])
        self.assertEqual(estado['desclassificados'], [])
        self.assertEqual(estado['posicao'], 0)

    def test_login_uses_pkce_and_likes_need_login(self):
        fake = FakeX(
            likers=['10', '11', '14'],
            reposters=['10', '11', '14'],
            following={u: ['1'] for u in ('10', '11', '14')},
        )

        def steps(client):
            self.configurar(client)
            r = client.get('/sorteio/login', follow_redirects=False)
            url = httpx.URL(r.headers['location'])
            self.assertEqual(url.host, 'x.com')
            self.assertEqual(url.params['code_challenge_method'], 'S256')
            self.assertIn('like.read', url.params['scope'])
            ruim = client.get(
                '/sorteio/callback', params={'state': 'falso', 'code': 'x'}, follow_redirects=False
            )
            self.assertIn('login=erro', ruim.headers['location'])
            client.post('/sorteio/iniciar')
            r = client.post('/sorteio/proximo')
            self.assertEqual(r.status_code, 502)
            self.assertIn('Entrar com X', r.json()['detail'])
            return client.get('/sorteio/estado').json()

        estado = self.run_client(fake, steps)
        self.assertNotIn('/2/tweets/100/liking_users', fake.calls)
        self.assertEqual(estado['posicao'], 0)
        self.assertIsNone(estado['login']['username'])

    def test_login_with_other_account_is_flagged(self):
        fake = FakeX([], [], {})
        fake.login_como = 'outra'

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            return client.get('/sorteio/estado').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(estado['login']['username'], 'outra')
        self.assertFalse(estado['login']['conta_certa'])
        self.assertIn('code_verifier=', fake.token_body)

    def test_start_collects_and_cuts_off_at_click(self):
        fake = FakeX([], [], {})

        def steps(client):
            self.configurar(client)
            return client.post('/sorteio/iniciar').json()

        estado = self.run_client(fake, steps)
        self.assertIn('/2/tweets/search/recent', fake.calls)
        self.assertEqual(estado['total_ordem'], 3)
        self.assertIsNotNone(estado['encerramento'])
        self.assertEqual(estado['periodo']['inicio'], '2026-11-17T22:35:00.000Z')

    def test_unconfirmed_like_disqualifies_and_draw_continues(self):
        fake = FakeX(
            likers=['11', '98', '99'],
            reposters=['10', '11', '14'],
            following={u: ['1'] for u in ('10', '11', '14')},
            like_count=5,
        )

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            client.post('/sorteio/iniciar')
            return client.post('/sorteio/proximo').json()

        estado = self.run_client(fake, steps)
        self.assertIsNone(estado['candidato'])
        self.assertEqual([g['user']['id'] for g in estado['ganhadores']], ['11'])
        self.assertTrue(all(r['ok'] for r in estado['ganhadores'][0]['regras']))
        for d in estado['desclassificados']:
            self.assertIn('não foi possível confirmar', d['regras'][1]['detalhe'])

    def test_rate_limit_does_not_consume_candidate(self):
        fake = FakeX(likers=['10', '11', '14'], reposters=['10', '11', '14'], following={})
        fake.status = {'/2/tweets/100/liking_users': 429}

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            client.post('/sorteio/participantes')
            client.post('/sorteio/iniciar')
            r = client.post('/sorteio/proximo')
            self.assertEqual(r.status_code, 429)
            self.assertIn('Limite', r.json()['detail'])
            return client.get('/sorteio/estado').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(estado['posicao'], 0)
        self.assertEqual(estado['desclassificados'], [])

    def test_forbidden_endpoint_is_inconclusive_not_failure(self):
        fake = FakeX(likers=['10', '11', '14'], reposters=['10', '11', '14'], following={})
        fake.status = {f'/2/users/{u}/following': 403 for u in ('10', '11', '14')}

        def steps(client):
            self.configurar(client)
            self.entrar(client)
            client.post('/sorteio/participantes')
            client.post('/sorteio/iniciar')
            r = client.post('/sorteio/proximo')
            self.assertEqual(r.status_code, 502)
            self.assertIn('403', r.json()['detail'])
            return client.get('/sorteio/estado').json()

        estado = self.run_client(fake, steps)
        self.assertEqual(estado['posicao'], 0)
        self.assertEqual(estado['ganhadores'], [])
        self.assertEqual(estado['desclassificados'], [])

    def test_demo_mode_blocks_x_calls(self):
        with patch.dict(os.environ, {'APP_MODE': 'demo'}), TestClient(service.app) as client:
            self.assertEqual(client.get('/sorteio').status_code, 200)
            r = client.post(
                '/sorteio/configurar', json={'post': '100', 'perfil': 'a', 'post_fixado': '200'}
            )
            self.assertEqual(r.status_code, 409)


if __name__ == '__main__':
    unittest.main()
