import asyncio
import base64
import binascii
import logging
import os
import secrets
import socket
import ssl
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import contador
import sorteio

load_dotenv(Path(__file__).with_name('.env'))
logger = logging.getLogger('uvicorn.error')
pendentes, aprovados = [], []
since_id = None
ultimo_erro = None
ultima_coleta = None
ultimo_total = 0
ultima_verificacao = None
total_removidos = 0


def descrever_falha(exc, etapa):
    cause = exc
    visited = set()
    while cause is not None and id(cause) not in visited:
        visited.add(id(cause))
        if isinstance(cause, socket.gaierror):
            return f'{etapa}: falha de DNS ao resolver api.x.com. Verifique a conexao/DNS da rede.'
        if isinstance(cause, ssl.SSLError):
            return f'{etapa}: falha na conexao segura TLS com o X.'
        cause = cause.__cause__ or cause.__context__
    if isinstance(exc, httpx.TimeoutException):
        return f'{etapa}: o X nao respondeu dentro do tempo limite.'
    if isinstance(exc, httpx.RequestError):
        return f'{etapa}: falha de conexao com o X ({type(exc).__name__}).'
    return f'{etapa}: resposta incompleta ou formato inesperado do X ({type(exc).__name__}).'


async def verificar_disponibilidade(client):
    """Remove apenas IDs explicitamente indisponiveis; ausencia nao prova exclusao."""
    global ultima_verificacao, total_removidos
    ids = list(dict.fromkeys(p['id'] for p in pendentes + aprovados))
    for start in range(0, len(ids), 100):
        batch = set(ids[start : start + 100])
        response = await client.get(
            'https://api.x.com/2/tweets',
            params={'ids': ','.join(sorted(batch))},
            headers={'Authorization': f'Bearer {os.environ["X_BEARER_TOKEN"]}'},
        )
        response.raise_for_status()
        dados = response.json()
        presentes = {post['id'] for post in dados.get('data', [])}
        removidos = set()
        desconhecidos = False
        for error in dados.get('errors', []):
            post_id = str(error.get('resource_id', error.get('value', '')))
            kind = error.get('type', '').rstrip('/').rsplit('/', 1)[-1]
            if (
                post_id in batch
                and error.get('resource_type') in ('tweet', 'post')
                and kind in ('resource-not-found', 'not-authorized-for-resource')
                and post_id not in presentes
            ):
                removidos.add(post_id)
            else:
                desconhecidos = True
        async with app.state.approval_lock:
            before = len(pendentes) + len(aprovados)
            pendentes[:] = [p for p in pendentes if p['id'] not in removidos]
            aprovados[:] = [p for p in aprovados if p['id'] not in removidos]
            total_removidos += before - len(pendentes) - len(aprovados)
        if desconhecidos or batch - presentes - removidos:
            raise ValueError('Verificacao incompleta; posts sem confirmacao foram preservados.')
    ultima_verificacao = time.time()


async def coletar(client):
    """Avanca o cursor somente depois de ler todas as paginas."""
    global since_id, ultima_coleta, ultimo_total
    params = {
        'query': os.getenv('X_QUERY', '#suafesta -is:retweet -is:reply'),
        'max_results': 100,
        'sort_order': 'recency',
        'tweet.fields': 'author_id,created_at,entities,public_metrics,attachments',
        'expansions': 'author_id,attachments.media_keys',
        'user.fields': 'name,username,profile_image_url',
        'media.fields': 'type,url,preview_image_url,alt_text,width,height',
    }
    if since_id:
        params['since_id'] = since_id
    posts = {}
    while True:
        response = await client.get(
            'https://api.x.com/2/tweets/search/recent',
            params=params,
            headers={'Authorization': f'Bearer {os.environ["X_BEARER_TOKEN"]}'},
        )
        response.raise_for_status()
        dados = response.json()
        if dados.get('errors'):
            raise ValueError('Resposta parcial do X; cursor preservado.')
        users = {user['id']: user for user in dados.get('includes', {}).get('users', [])}
        media = {item['media_key']: item for item in dados.get('includes', {}).get('media', [])}
        for post in dados.get('data', []):
            posts[post['id']] = {
                **post,
                'author': users.get(post.get('author_id'), {}),
                'hashtags': [h['tag'] for h in post.get('entities', {}).get('hashtags', [])],
                'media': [
                    media[key]
                    for key in post.get('attachments', {}).get('media_keys', [])
                    if key in media
                ],
            }
        token = dados.get('meta', {}).get('next_token')
        if not token:
            break
        params['next_token'] = token
    conhecidos = {p['id'] for p in pendentes + aprovados}
    pendentes.extend(
        p for p in sorted(posts.values(), key=lambda p: int(p['id'])) if p['id'] not in conhecidos
    )
    if posts:
        since_id = max(posts, key=int)
    ultima_coleta = time.time()
    ultimo_total = len(posts)


async def polling():
    global ultimo_erro
    async with httpx.AsyncClient(timeout=20) as client:
        while True:
            intervalo = app.state.interval
            espera = intervalo
            etapa = 'Busca de posts'
            try:
                async with app.state.collection_lock:
                    await coletar(client)
                    etapa = 'Verificacao de exclusoes'
                    await verificar_disponibilidade(client)
                ultimo_erro = None
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                ultimo_erro = f'{etapa}: X respondeu HTTP {status}'
                espera = max(intervalo, 60)
                if status == 429:
                    try:
                        espera = max(
                            espera,
                            float(exc.response.headers.get('x-rate-limit-reset', '0'))
                            - time.time()
                            + 1,
                        )
                    except ValueError:
                        pass
                logger.warning('%s; nova tentativa em %.0fs', ultimo_erro, espera)
            except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
                ultimo_erro = descrever_falha(exc, etapa)
                espera = max(intervalo, 30)
                logger.warning(ultimo_erro)
            app.state.next_poll = time.time() + espera
            try:
                await asyncio.wait_for(app.state.wake.wait(), timeout=espera)
            except asyncio.TimeoutError:
                pass
            app.state.wake.clear()


@asynccontextmanager
async def lifespan(app):
    modo = os.getenv('APP_MODE', 'demo').lower()
    if modo not in {'demo', 'live'}:
        raise RuntimeError('APP_MODE deve ser demo ou live')
    if float(os.getenv('POLL_INTERVAL_SECONDS', '30')) < 1:
        raise RuntimeError('POLL_INTERVAL_SECONDS deve ser pelo menos 1')
    app.state.mode = modo
    app.state.approval_lock = asyncio.Lock()
    app.state.collection_lock = asyncio.Lock()
    app.state.wake = asyncio.Event()
    app.state.interval = float(os.getenv('POLL_INTERVAL_SECONDS', '30'))
    app.state.next_poll = None
    app.state.moderacao = os.getenv('MODERACAO_ATIVA', 'true').strip().lower() not in {
        'false',
        '0',
        'nao',
        'não',
    }
    task = None
    if modo == 'live':
        if not os.getenv('X_BEARER_TOKEN'):
            raise RuntimeError('Preencha X_BEARER_TOKEN no .env')
        if os.getenv('WEBHOOK_TELAO') and httpx.URL(os.environ['WEBHOOK_TELAO']).scheme not in {
            'http',
            'https',
        }:
            raise RuntimeError('WEBHOOK_TELAO deve ser uma URL HTTP(S)')
        if app.state.moderacao:
            task = asyncio.create_task(polling())
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title='X API - Moderacao para telao', lifespan=lifespan)
static_dir = Path(__file__).with_name('static')
app.mount('/static', StaticFiles(directory=static_dir), name='static')
app.include_router(sorteio.router)
app.include_router(contador.router)
ROTAS_PUBLICAS = {'/health', '/sorteio/callback'}


@app.middleware('http')
async def exigir_senha(request: Request, call_next):
    """Basic Auth em tudo quando APP_SENHA existe; o callback do X volta sem credenciais garantidas."""
    senha = os.getenv('APP_SENHA')
    if not senha or request.url.path in ROTAS_PUBLICAS:
        return await call_next(request)
    usuario = os.getenv('APP_USUARIO', 'admin')
    esquema, _, valor = request.headers.get('authorization', '').partition(' ')
    try:
        informado_usuario, _, informada_senha = (
            base64.b64decode(valor).decode('utf-8').partition(':')
        )
    except (binascii.Error, UnicodeDecodeError):
        informado_usuario = informada_senha = ''
    if (
        esquema.lower() == 'basic'
        and secrets.compare_digest(informado_usuario.encode(), usuario.encode())
        and secrets.compare_digest(informada_senha.encode(), senha.encode())
    ):
        return await call_next(request)
    return Response(
        'Acesso restrito.',
        status_code=401,
        headers={'WWW-Authenticate': 'Basic realm="Lakraya", charset="UTF-8"'},
    )


@app.get('/', include_in_schema=False)
async def painel():
    return FileResponse(static_dir / 'index.html')


@app.get('/sorteio', include_in_schema=False)
async def pagina_sorteio():
    return FileResponse(static_dir / 'sorteio.html')


@app.get('/telao', include_in_schema=False)
async def telao():
    return FileResponse(static_dir / 'telao.html')


class IntervalConfig(BaseModel):
    seconds: int = Field(ge=20, le=300)


@app.post('/intervalo')
async def intervalo(config: IntervalConfig):
    app.state.interval = config.seconds
    return {'seconds': app.state.interval}


@app.post('/coletar')
async def solicitar_coleta():
    if app.state.mode == 'demo':
        return {
            'ok': True,
            'message': 'Modo demo: coleta desativada. Use APP_MODE=live para consultar o X.',
        }
    if not app.state.moderacao:
        return {'ok': True, 'message': 'Coleta da moderação desligada (MODERACAO_ATIVA=false).'}
    if app.state.collection_lock.locked():
        return {'ok': True, 'message': 'Uma coleta já está em andamento.'}
    if ultimo_erro and app.state.next_poll and time.time() < app.state.next_poll:
        raise HTTPException(429, 'Aguarde a próxima tentativa após a falha do X.')
    app.state.wake.set()
    return {'ok': True, 'message': 'Consulta solicitada. Acompanhe o status no painel.'}


@app.get('/health')
async def health():
    return {
        'status': 'degraded' if ultimo_erro else 'ok',
        'mode': app.state.mode,
        'ultimo_erro': ultimo_erro,
        'query': os.getenv('X_QUERY', '#suafesta -is:retweet -is:reply'),
        'interval': app.state.interval,
        'ultima_coleta': ultima_coleta,
        'ultimo_total': ultimo_total,
        'next_poll': app.state.next_poll,
        'ultima_verificacao': ultima_verificacao,
        'total_removidos': total_removidos,
        'coletando': app.state.collection_lock.locked(),
        'moderacao_ativa': app.state.moderacao,
        'webhook_configurado': bool(os.getenv('WEBHOOK_TELAO')),
        'pendentes': len(pendentes),
        'aprovados': len(aprovados),
    }


@app.get('/pendentes')
async def listar_pendentes():
    return pendentes


@app.get('/aprovados')
async def listar_aprovados():
    return aprovados


FUNDOS = [
    ('todas-com-djs', 'Todas as festas · com DJs'),
    ('todas-sem-djs', 'Todas as festas · sem DJs'),
    ('lakraya-1ano', 'Lakraya #1 ano'),
    ('coisas-quentes', 'Coisas Quentes'),
    ('danca-que-passa', 'Dança Que Passa'),
    ('baile-da-lakraya', 'Baile da Lakraya'),
    ('kobras-e-lakrayas', 'Kobras & Lakrayas'),
    ('lakraya-todas-transicoes', 'Todas as festas · lacraia cromada'),
    ('lakraya-1-ano-transicoes', 'Lakraya #1 ano · lacraia cromada'),
    ('coisas-quentes-transicoes', 'Coisas Quentes · lacraia cromada, fundo branco'),
    ('coisas-quentes-transicoes-cor', 'Coisas Quentes · lacraia cromada, fundo vermelho'),
    ('danca-que-passa-transicoes-cor', 'Dança Que Passa · lacraia cromada, fundo roxo'),
    ('baile-da-lakraya-transicoes', 'Baile da Lakraya · lacraia cromada, fundo branco'),
    ('baile-da-lakraya-transicoes-cor', 'Baile da Lakraya · lacraia cromada, fundo laranja'),
    ('kobras-e-lakrayas-transicoes', 'Kobras & Lakrayas · lacraia cromada, fundo branco'),
    ('kobras-e-lakrayas-transicoes-cor', 'Kobras & Lakrayas · lacraia cromada, fundo vinho'),
]
fundo_atual = FUNDOS[0][0]


class FundoEscolha(BaseModel):
    id: str


def versionar(caminho):
    arquivo = static_dir / caminho
    versao = int(arquivo.stat().st_mtime) if arquivo.exists() else 0
    return f'/static/{caminho}?v={versao}'


def estado_fundo():
    return {
        'atual': fundo_atual,
        'opcoes': [
            {
                'id': fundo_id,
                'nome': nome,
                'video': versionar(f'fundos/{fundo_id}.mp4'),
                'imagem': versionar(f'fundos/{fundo_id}.jpg'),
            }
            for fundo_id, nome in FUNDOS
        ],
    }


@app.get('/fundo')
async def ver_fundo():
    return estado_fundo()


@app.post('/fundo')
async def trocar_fundo(escolha: FundoEscolha):
    global fundo_atual
    if escolha.id not in dict(FUNDOS):
        raise HTTPException(404, 'Fundo não encontrado.')
    fundo_atual = escolha.id
    return estado_fundo()


@app.post('/aprovar/{post_id}')
async def aprovar(post_id: str):
    async with app.state.approval_lock:
        post = next((p for p in pendentes if p['id'] == post_id), None)
        if post is None:
            return {'ok': False}
        if app.state.mode == 'live' and os.getenv('WEBHOOK_TELAO'):
            try:
                async with httpx.AsyncClient(timeout=20) as client:
                    response = await client.post(
                        os.environ['WEBHOOK_TELAO'], json=post, headers={'Idempotency-Key': post_id}
                    )
                    response.raise_for_status()
            except httpx.HTTPError:
                raise HTTPException(502, 'Falha no webhook; post mantido em pendentes.') from None
        pendentes.remove(post)
        aprovados.append(post)
        return {'ok': True}
