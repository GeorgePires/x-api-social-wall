import asyncio
import os
import socket
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app as service


class AppTests(unittest.TestCase):
    def test_network_diagnostics_do_not_expose_exception_secrets(self):
        dns = socket.gaierror(11002, 'private detail')
        network = httpx.ConnectError('secret-token')
        network.__cause__ = dns
        message = service.descrever_falha(network, 'Busca de posts')
        self.assertIn('DNS', message)
        self.assertNotIn('secret-token', message)
        self.assertNotIn('private detail', message)
        self.assertIn('tempo limite', service.descrever_falha(httpx.ReadTimeout('secret'), 'Busca'))
        self.assertIn('Verificacao', service.descrever_falha(ValueError('secret'), 'Verificacao'))

    def setUp(self):
        service.pendentes.clear()
        service.aprovados.clear()
        service.since_id = None
        service.ultimo_erro = None
        service.ultima_coleta = None
        service.ultimo_total = 0
        service.ultima_verificacao = None
        service.total_removidos = 0

    def test_deleted_posts_removed_from_both_queues(self):
        service.pendentes.extend([{'id': '10'}, {'id': '11'}])
        service.aprovados.append({'id': '12'})

        async def run():
            service.app.state.approval_lock = asyncio.Lock()

            def handler(request):
                self.assertEqual(request.url.path, '/2/tweets')
                return httpx.Response(
                    200,
                    json={
                        'data': [{'id': '11'}],
                        'errors': [
                            {
                                'resource_id': post_id,
                                'resource_type': 'tweet',
                                'type': 'https://api.x.com/2/problems/resource-not-found',
                            }
                            for post_id in ['10', '12']
                        ],
                    },
                )

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                await service.verificar_disponibilidade(client)

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())
        self.assertEqual(service.pendentes, [{'id': '11'}])
        self.assertEqual(service.aprovados, [])
        self.assertEqual(service.total_removidos, 2)

    def test_lookup_failures_do_not_remove_posts(self):
        async def run():
            service.app.state.approval_lock = asyncio.Lock()
            for status, body in [
                (429, {}),
                (401, {}),
                (500, {}),
                (200, {}),
                (
                    200,
                    {
                        'errors': [
                            {
                                'resource_id': '10',
                                'resource_type': 'user',
                                'type': 'https://api.x.com/2/problems/resource-not-found',
                            }
                        ]
                    },
                ),
            ]:
                service.pendentes[:] = [{'id': '10'}]
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body))
                ) as client:
                    with self.assertRaises((httpx.HTTPStatusError, ValueError)):
                        await service.verificar_disponibilidade(client)
                self.assertEqual(service.pendentes, [{'id': '10'}])

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())

    def test_lookup_batches_at_most_100_ids(self):
        service.pendentes[:] = [{'id': str(i)} for i in range(1, 102)]
        sizes = []

        async def run():
            service.app.state.approval_lock = asyncio.Lock()

            def handler(request):
                ids = request.url.params['ids'].split(',')
                sizes.append(len(ids))
                return httpx.Response(200, json={'data': [{'id': i} for i in ids]})

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                await service.verificar_disponibilidade(client)

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())
        self.assertEqual(sizes, [100, 1])

    def test_live_without_webhook_and_enriched_author(self):
        async def idle():
            await asyncio.Event().wait()

        with patch.dict(
            os.environ, {'APP_MODE': 'live', 'X_BEARER_TOKEN': 'fake', 'WEBHOOK_TELAO': ''}
        ):
            with patch.object(service, 'polling', idle), TestClient(service.app) as client:
                service.pendentes.append({'id': '20', 'text': 'Hello'})
                self.assertTrue(client.post('/aprovar/20').json()['ok'])
                self.assertEqual(client.get('/').status_code, 200)
                self.assertEqual(client.get('/telao').status_code, 200)
                self.assertFalse(client.get('/health').json()['webhook_configurado'])
                self.assertEqual(
                    client.post('/intervalo', json={'seconds': 20}).json()['seconds'], 20
                )
                self.assertEqual(client.post('/intervalo', json={'seconds': 0}).status_code, 422)

    def test_author_fields_and_empty_success(self):
        def handler(request):
            self.assertIn('author_id', request.url.params['expansions'].split(','))
            self.assertIn('entities', request.url.params['tweet.fields'])
            return httpx.Response(
                200,
                json={
                    'data': [
                        {
                            'id': '20',
                            'author_id': '2',
                            'text': '#festa',
                            'entities': {'hashtags': [{'tag': 'festa'}]},
                        }
                    ],
                    'includes': {'users': [{'id': '2', 'name': 'Ana', 'username': 'ana'}]},
                },
            )

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                await service.coletar(client)
            self.assertEqual(service.pendentes[0]['author']['username'], 'ana')
            self.assertEqual(service.pendentes[0]['hashtags'], ['festa'])
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda r: httpx.Response(200, json={'meta': {'result_count': 0}})
                )
            ) as client:
                await service.coletar(client)
            self.assertIsNotNone(service.ultima_coleta)
            self.assertEqual(service.ultimo_total, 0)
            self.assertEqual(service.since_id, '20')

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())

    def test_demo_approval_and_duplicate(self):
        service.pendentes.extend(
            [{'id': 'demo-1', 'text': 'fixture'}, {'id': 'demo-2', 'text': 'fixture'}]
        )
        with patch.dict(os.environ, {'APP_MODE': 'demo'}), TestClient(service.app) as client:
            self.assertEqual(client.get('/health').json()['mode'], 'demo')
            self.assertEqual(len(client.get('/pendentes').json()), 2)
            self.assertTrue(client.post('/aprovar/demo-1').json()['ok'])
            self.assertFalse(client.post('/aprovar/demo-1').json()['ok'])
            self.assertEqual(len(client.get('/aprovados').json()), 1)

    def test_background_can_be_switched_and_rejects_unknown(self):
        service.fundo_atual = service.FUNDOS[0][0]
        with patch.dict(os.environ, {'APP_MODE': 'demo'}), TestClient(service.app) as client:
            estado = client.get('/fundo').json()
            self.assertEqual(estado['atual'], 'todas-com-djs')
            self.assertEqual(len(estado['opcoes']), len(service.FUNDOS))
            for opcao in estado['opcoes']:
                for chave in ('video', 'imagem'):
                    arquivo = service.static_dir / opcao[chave].split('?')[0].removeprefix(
                        '/static/'
                    )
                    self.assertTrue(arquivo.exists(), arquivo)
            self.assertTrue(
                estado['opcoes'][3]['video'].startswith('/static/fundos/coisas-quentes.mp4?v=')
            )
            self.assertEqual(
                client.post('/fundo', json={'id': 'coisas-quentes'}).json()['atual'],
                'coisas-quentes',
            )
            self.assertEqual(client.get('/fundo').json()['atual'], 'coisas-quentes')
            self.assertEqual(client.post('/fundo', json={'id': 'nao-existe'}).status_code, 404)
            self.assertEqual(client.get('/fundo').json()['atual'], 'coisas-quentes')
        service.fundo_atual = service.FUNDOS[0][0]

    def test_media_are_linked_by_key_in_attachment_order(self):
        def handler(request):
            self.assertIn('attachments.media_keys', request.url.params['expansions'])
            self.assertIn('attachments', request.url.params['tweet.fields'])
            self.assertIn('url', request.url.params['media.fields'])
            return httpx.Response(
                200,
                json={
                    'data': [
                        {
                            'id': '21',
                            'text': 'Fotos',
                            'attachments': {'media_keys': ['b', 'a', 'missing']},
                        },
                        {'id': '22', 'text': 'Sem imagem'},
                    ],
                    'includes': {
                        'media': [
                            {
                                'media_key': 'a',
                                'type': 'photo',
                                'url': 'https://pbs.twimg.com/media/a.jpg',
                            },
                            {
                                'media_key': 'b',
                                'type': 'photo',
                                'url': 'https://pbs.twimg.com/media/b.jpg',
                                'alt_text': 'Foto B',
                            },
                            {
                                'media_key': 'other',
                                'type': 'photo',
                                'url': 'https://pbs.twimg.com/media/other.jpg',
                            },
                        ]
                    },
                },
            )

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                await service.coletar(client)

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())
        self.assertEqual([m['media_key'] for m in service.pendentes[0]['media']], ['b', 'a'])
        self.assertEqual(service.pendentes[0]['media'][0]['alt_text'], 'Foto B')
        self.assertEqual(service.pendentes[1]['media'], [])

    def test_webhook_failure_keeps_pending(self):
        service.pendentes.extend(
            [{'id': 'demo-1', 'text': 'fixture'}, {'id': 'demo-2', 'text': 'fixture'}]
        )

        async def fail(*args, **kwargs):
            raise httpx.ConnectError('mock failure')

        with patch.dict(os.environ, {'APP_MODE': 'demo', 'WEBHOOK_TELAO': 'https://example.test'}):
            with TestClient(service.app) as client:
                service.app.state.mode = 'live'
                with patch.object(httpx.AsyncClient, 'post', fail):
                    self.assertEqual(client.post('/aprovar/demo-1').status_code, 502)
                self.assertEqual(len(service.pendentes), 2)
                self.assertEqual(service.aprovados, [])

    def test_pagination_and_deduplication(self):
        def handler(request):
            if 'next_token' in request.url.params:
                return httpx.Response(200, json={'data': [{'id': '11', 'text': 'older'}]})
            return httpx.Response(
                200, json={'data': [{'id': '12', 'text': 'newer'}], 'meta': {'next_token': 'page2'}}
            )

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                await service.coletar(client)
                await service.coletar(client)

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())
        self.assertEqual([p['id'] for p in service.pendentes], ['11', '12'])
        self.assertEqual(service.since_id, '12')

    def test_partial_pagination_failure_preserves_cursor(self):
        service.since_id = '10'

        def handler(request):
            if 'next_token' in request.url.params:
                return httpx.Response(429)
            return httpx.Response(
                200, json={'data': [{'id': '12'}], 'meta': {'next_token': 'page2'}}
            )

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                with self.assertRaises(httpx.HTTPStatusError):
                    await service.coletar(client)

        with patch.dict(os.environ, {'X_BEARER_TOKEN': 'fake'}):
            asyncio.run(run())
        self.assertEqual(service.since_id, '10')
        self.assertEqual(service.pendentes, [])

    def test_password_protects_pages_but_not_health_or_callback(self):
        with (
            patch.dict(
                os.environ, {'APP_MODE': 'demo', 'APP_USUARIO': 'lakraya', 'APP_SENHA': 's3nha'}
            ),
            TestClient(service.app) as client,
        ):
            negado = client.get('/sorteio')
            self.assertEqual(negado.status_code, 401)
            self.assertIn('Basic', negado.headers['www-authenticate'])
            self.assertEqual(client.get('/pendentes', auth=('lakraya', 'errada')).status_code, 401)
            self.assertEqual(client.get('/static/sorteio.js').status_code, 401)
            self.assertEqual(client.get('/sorteio', auth=('lakraya', 's3nha')).status_code, 200)
            self.assertEqual(client.get('/health').status_code, 200)
            self.assertNotEqual(
                client.get('/sorteio/callback', follow_redirects=False).status_code, 401
            )

    def test_moderation_polling_can_be_turned_off(self):
        chamado = []

        async def polling():
            chamado.append(True)

        env = {
            'APP_MODE': 'live',
            'X_BEARER_TOKEN': 'fake',
            'WEBHOOK_TELAO': '',
            'MODERACAO_ATIVA': 'false',
        }
        with (
            patch.dict(os.environ, env),
            patch.object(service, 'polling', polling),
            TestClient(service.app) as client,
        ):
            self.assertFalse(client.get('/health').json()['moderacao_ativa'])
            self.assertIn('desligada', client.post('/coletar').json()['message'])
        self.assertEqual(chamado, [])


if __name__ == '__main__':
    unittest.main()
