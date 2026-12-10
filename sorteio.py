"""Sorteio com verificacao das regras no X.

Fluxo: configurar -> coletar comentarios -> iniciar (embaralha) -> proximo (verifica
candidatos na ordem sorteada ate achar um ganhador) -> decidir (casos indeterminados).

As regras sao verificadas somente para os candidatos sorteados, nunca para todos os
participantes, para reduzir leituras cobradas pelo X. Listas de curtidas e reposts sao
carregadas sob demanda e reaproveitadas entre candidatos.
"""

import asyncio
import base64
import hashlib
import json
import os
import random
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

API = 'https://api.x.com/2'
RESULTADOS_DIR = Path(__file__).with_name('sorteios')
router = APIRouter(prefix='/sorteio', tags=['Sorteio'])


class LimiteX(Exception):
    """429 do X: interrompe sem consumir o candidato atual."""


class ErroX(Exception):
    """Falha de acesso que impede concluir uma verificacao."""


class AcessoNegado(ErroX):
    """401/403: repetir a mesma consulta nao muda o resultado."""


def extrair_post_id(texto):
    texto = (texto or '').strip()
    match = re.search(r'/status(?:es)?/(\d{1,25})', texto) or re.fullmatch(r'(\d{1,25})', texto)
    if not match:
        raise ValueError(f'Link ou ID de post inválido: {texto!r}')
    return match.group(1)


def extrair_usuario(texto):
    texto = (texto or '').strip()
    match = re.search(r'(?:x|twitter)\.com/@?([A-Za-z0-9_]{1,15})(?:[/?#]|$)', texto)
    nome = match.group(1) if match else texto.lstrip('@')
    if not re.fullmatch(r'[A-Za-z0-9_]{1,15}', nome):
        raise ValueError(f'Perfil inválido: {texto!r}')
    return nome


login = {}
oauth_pendentes = {}
ESCOPOS = 'tweet.read users.read like.read'


def token_login():
    if login.get('token') and login['expira_em'] > time.time() + 30:
        return login['token']
    return None


def redirect_uri():
    return os.getenv('X_REDIRECT_URI', 'http://127.0.0.1:8000/sorteio/callback')


async def chamar_x(client, path, params=None, token=None):
    response = await client.get(
        API + path,
        params=params or {},
        headers={'Authorization': f'Bearer {token or os.environ["X_BEARER_TOKEN"]}'},
    )
    if response.status_code == 429:
        reset = response.headers.get('x-rate-limit-reset')
        quando = (
            time.strftime('%H:%M:%S', time.localtime(float(reset)))
            if reset and reset.isdigit()
            else 'alguns minutos'
        )
        raise LimiteX(f'Limite de requisições do X atingido. Tente novamente após {quando}.')
    if response.status_code in (401, 403):
        raise AcessoNegado(
            f'X negou acesso a {path} (HTTP {response.status_code}). '
            'O plano/token pode não incluir este endpoint.'
        )
    if response.status_code >= 400:
        raise ErroX(f'X respondeu HTTP {response.status_code} em {path}.')
    return response.json()


class ListaUsuarios:
    """Usuarios de liking_users/retweeted_by, paginados sob demanda com cache."""

    def __init__(self, path, total_esperado, max_paginas, exige_login=False):
        self.path, self.total_esperado, self.max_paginas = path, total_esperado, max_paginas
        self.exige_login = exige_login
        self.ids, self.token, self.esgotada, self.paginas = set(), None, False, 0
        self.bloqueio = None

    async def contem(self, client, user_id):
        if self.bloqueio:
            return None, self.bloqueio
        token_usuario = None
        if self.exige_login and user_id not in self.ids and not self.esgotada:
            token_usuario = token_login()
            if not token_usuario:
                perfil = sorteio.config['perfil'] if sorteio.config else 'o perfil oficial'
                return None, (
                    f'O X só mostra quem curtiu para o autor do post. Clique em "Entrar com X" '
                    f'logado como @{perfil} para conferir automaticamente, ou confira manualmente.'
                )
        while user_id not in self.ids and not self.esgotada and self.paginas < self.max_paginas:
            params = {'max_results': 100}
            if self.token:
                params['pagination_token'] = self.token
            try:
                dados = await chamar_x(client, self.path, params, token_usuario)
            except AcessoNegado as exc:
                self.bloqueio = (
                    f'{exc} Consulta desativada nesta configuração; confira manualmente no X.'
                )
                return None, self.bloqueio
            self.ids.update(u['id'] for u in dados.get('data', []))
            self.paginas += 1
            self.token = dados.get('meta', {}).get('next_token')
            self.esgotada = not self.token
        if user_id in self.ids:
            return True, None
        if self.esgotada and len(self.ids) >= self.total_esperado:
            return False, f'Não encontrado entre {len(self.ids)} usuários (lista completa).'
        if self.esgotada:
            return False, (
                f'Não aparece na lista devolvida pelo X ({len(self.ids)} de {self.total_esperado} '
                'usuários); não foi possível confirmar.'
            )
        return False, (
            f'Não encontrado nas {self.max_paginas} páginas consultadas; '
            'não foi possível confirmar.'
        )

    def resumo(self):
        return {
            'carregados': len(self.ids),
            'total_x': self.total_esperado,
            'paginas': self.paginas,
            'completa': self.esgotada,
            'bloqueada': bool(self.bloqueio),
        }


class Sorteio:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.reset_config()

    def reset_config(self):
        self.config = None
        self.conta = None
        self.posts = {}
        self.avisos = []
        self.participantes = {}
        self.ignorados = {'respostas_a_comentarios': 0, 'da_propria_conta': 0}
        self.since_id = None
        self.ultima_coleta = None
        self.curtidas = self.reposts = None
        self.reset_rodada()

    def reset_rodada(self):
        self.semente = None
        self.ordem = []
        self.pesos = {}
        self.posicao = 0
        self.candidato = None
        self.ganhadores = []
        self.desclassificados = []
        self.iniciado_em = None
        self.encerramento = None
        self.arquivo = None

    def elegiveis(self):
        return sorted(
            (p for p in self.participantes.values() if p['marcacoes']),
            key=lambda p: int(p['user']['id']),
        )

    def estado(self):
        logado = login.get('username') if token_login() else None
        return {
            'login': {
                'oauth_configurado': bool(os.getenv('X_CLIENT_ID')),
                'username': logado,
                'expira_em': login.get('expira_em') if logado else None,
                'conta_certa': bool(
                    logado and self.conta and logado.lower() == self.conta['username'].lower()
                ),
            },
            'config': self.config,
            'conta': self.conta,
            'posts': self.posts,
            'avisos': self.avisos,
            'ultima_coleta': self.ultima_coleta,
            'ignorados': self.ignorados,
            'total_comentaristas': len(self.participantes),
            'total_elegiveis': len(self.elegiveis()),
            'participantes': sorted(
                self.participantes.values(), key=lambda p: p['comentario']['id'], reverse=True
            ),
            'curtidas': self.curtidas.resumo() if self.curtidas else None,
            'reposts': self.reposts.resumo() if self.reposts else None,
            'semente': self.semente,
            'iniciado_em': self.iniciado_em,
            'encerramento': self.encerramento,
            'periodo': {
                'inicio': self.posts.get((self.config or {}).get('post_id'), {}).get('created_at'),
                'fim': self.encerramento,
            },
            'posicao': self.posicao,
            'total_ordem': len(self.ordem),
            'total_chances': sum(self.pesos.values()),
            'candidato': self.candidato,
            'ganhadores': self.ganhadores,
            'desclassificados': self.desclassificados,
            'arquivo': self.arquivo.name if self.arquivo else None,
        }

    def salvar(self):
        if not self.arquivo:
            return
        RESULTADOS_DIR.mkdir(exist_ok=True)
        dados = {
            **self.estado(),
            'ordem': self.ordem,
            'salvo_em': time.time(),
            'pesos': self.pesos,
            'como_reproduzir': (
                'rng = random.Random(semente); para cada (id, peso) em pesos, na ordem '
                'numerica dos ids: chave = rng.random() ** (1 / peso); ordem = ids por '
                'chave decrescente'
            ),
        }
        self.arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding='utf-8')


sorteio = Sorteio()


def comentado_ate(comentario, corte):
    criado = comentario.get('created_at')
    return not criado or datetime.fromisoformat(criado.replace('Z', '+00:00')) <= corte


def chances(participante, corte):
    """Uma chance por pessoa diferente marcada em comentarios ate o encerramento."""
    return len(
        {
            m.lower()
            for c in participante['validos']
            if comentado_ate(c, corte)
            for m in c['marcacoes']
        }
    )


def ordem_ponderada(ids_pesos, semente):
    """Sorteio sem reposicao com peso (Efraimidis-Spirakis): chave = u ** (1/peso)."""
    rng = random.Random(semente)
    chaves = {uid: rng.random() ** (1 / peso) for uid, peso in ids_pesos}
    return sorted(chaves, key=chaves.get, reverse=True)


def exigir_live(request):
    if request.app.state.mode != 'live':
        raise HTTPException(409, 'O sorteio consulta o X: use APP_MODE=live no .env e reinicie.')


def exigir_config():
    if not sorteio.config:
        raise HTTPException(409, 'Configure o sorteio primeiro.')


async def configurar_sorteio(client, post, perfil, post_fixado, ganhadores, max_paginas_seguindo):
    post_id, fixado_id, username = (
        extrair_post_id(post),
        extrair_post_id(post_fixado),
        extrair_usuario(perfil),
    )
    conta = (
        await chamar_x(
            client,
            f'/users/by/username/{username}',
            {'user.fields': 'pinned_tweet_id,public_metrics'},
        )
    ).get('data')
    if not conta:
        raise ErroX(f'Perfil @{username} não encontrado no X.')
    dados = await chamar_x(
        client,
        '/tweets',
        {
            'ids': f'{post_id},{fixado_id}',
            'tweet.fields': 'public_metrics,author_id,created_at,text',
        },
    )
    posts = {p['id']: p for p in dados.get('data', [])}
    for nome, pid in (('Post do sorteio', post_id), ('Post fixado', fixado_id)):
        if pid not in posts:
            raise ErroX(f'{nome} ({pid}) não encontrado ou inacessível no X.')
    avisos = []
    for nome, pid in (('post do sorteio', post_id), ('post fixado', fixado_id)):
        if posts[pid].get('author_id') != conta['id']:
            avisos.append(f'O {nome} não é de @{conta["username"]}.')
    if conta.get('pinned_tweet_id') != fixado_id:
        avisos.append(
            f'O post fixado atual de @{conta["username"]} é '
            f'{conta.get("pinned_tweet_id") or "nenhum"}, diferente do configurado.'
        )
    criado = posts[post_id].get('created_at')
    if criado:
        prazo = datetime.fromisoformat(criado.replace('Z', '+00:00')) + timedelta(days=7)
        avisos.append(
            'A busca recente do X só alcança os últimos 7 dias: colete os comentários '
            f'até {prazo.astimezone():%d/%m/%Y %H:%M} (horário deste computador), '
            'e colete de novo perto do encerramento para incluir os mais recentes.'
        )
    mesmo_post = sorteio.config and sorteio.config['post_id'] == post_id
    if not mesmo_post:
        sorteio.reset_config()
    sorteio.config = {
        'post_id': post_id,
        'post_fixado_id': fixado_id,
        'perfil': conta['username'],
        'ganhadores': ganhadores,
        'max_paginas_seguindo': max_paginas_seguindo,
    }
    sorteio.conta = conta
    sorteio.posts = posts
    sorteio.avisos = avisos
    max_listas = int(os.getenv('SORTEIO_MAX_PAGINAS_LISTAS', '50'))
    sorteio.curtidas = ListaUsuarios(
        f'/tweets/{post_id}/liking_users',
        posts[post_id].get('public_metrics', {}).get('like_count', 0),
        max_listas,
        exige_login=True,
    )
    sorteio.reposts = ListaUsuarios(
        f'/tweets/{fixado_id}/retweeted_by',
        posts[fixado_id].get('public_metrics', {}).get('retweet_count', 0),
        max_listas,
    )


async def coletar_comentarios(client):
    cfg, conta = sorteio.config, sorteio.conta
    params = {
        'query': f'conversation_id:{cfg["post_id"]} is:reply',
        'max_results': 100,
        'tweet.fields': 'author_id,created_at,entities,referenced_tweets',
        'expansions': 'author_id',
        'user.fields': 'name,username,profile_image_url,created_at,public_metrics',
    }
    if sorteio.since_id:
        params['since_id'] = sorteio.since_id
    novos = {}
    usuarios = {}
    while True:
        dados = await chamar_x(client, '/tweets/search/recent', params)
        usuarios.update({u['id']: u for u in dados.get('includes', {}).get('users', [])})
        novos.update({p['id']: p for p in dados.get('data', [])})
        token = dados.get('meta', {}).get('next_token')
        if not token:
            break
        params['next_token'] = token
    for post in sorted(novos.values(), key=lambda p: int(p['id'])):
        direto = any(
            r.get('type') == 'replied_to' and r.get('id') == cfg['post_id']
            for r in post.get('referenced_tweets', [])
        )
        if not direto:
            sorteio.ignorados['respostas_a_comentarios'] += 1
            continue
        if post.get('author_id') == conta['id']:
            sorteio.ignorados['da_propria_conta'] += 1
            continue
        user = usuarios.get(post['author_id'], {'id': post['author_id']})
        proprios = {conta['username'].lower(), (user.get('username') or '').lower()}
        marcacoes = list(
            {
                m['username'].lower(): m['username']
                for m in post.get('entities', {}).get('mentions', [])
                if m.get('username', '').lower() not in proprios
            }.values()
        )
        atual = sorteio.participantes.get(user['id'])
        comentario = {
            'id': post['id'],
            'text': post.get('text', ''),
            'created_at': post.get('created_at'),
        }
        if atual is None:
            atual = sorteio.participantes[user['id']] = {
                'user': user,
                'comentario': comentario,
                'marcacoes': [],
                'comentarios': 0,
                'validos': [],
            }
        atual['user'] = user
        if any(c['id'] == post['id'] for c in atual['validos']):
            continue
        atual['comentarios'] += 1
        if marcacoes:
            if not atual['validos']:
                atual['comentario'] = comentario
            atual['validos'].append({**comentario, 'marcacoes': marcacoes})
            vistos = {m.lower() for m in atual['marcacoes']}
            atual['marcacoes'] += [m for m in marcacoes if m.lower() not in vistos]
    if novos:
        sorteio.since_id = max(novos, key=int)
    sorteio.ultima_coleta = time.time()
    return len(novos)


async def segue_perfil(client, user_id):
    cfg = sorteio.config
    token, vistos = None, 0
    for _ in range(cfg['max_paginas_seguindo']):
        params = {'max_results': 100}
        if token:
            params['pagination_token'] = token
        dados = await chamar_x(client, f'/users/{user_id}/following', params)
        ids = [u['id'] for u in dados.get('data', [])]
        vistos += len(ids)
        if sorteio.conta['id'] in ids:
            return True, None
        token = dados.get('meta', {}).get('next_token')
        if not token:
            return False, f'Não segue @{cfg["perfil"]} (conferidos {vistos} perfis seguidos).'
    return False, (
        f'Não encontrado nos {vistos} perfis seguidos mais recentes; não foi possível confirmar.'
    )


async def verificar(client, participante):
    """Ordem do mais barato ao mais caro; para no primeiro descumprimento."""
    uid = participante['user']['id']
    regras = [
        {
            'regra': 'comentario',
            'nome': 'Comentou marcando alguém',
            'ok': True,
            'detalhe': (
                f'{sorteio.pesos.get(uid, len(participante["marcacoes"]))} pessoa(s) diferente(s) marcada(s): '
                + ', '.join('@' + m for m in participante['marcacoes'])
            ),
        }
    ]
    etapas = [
        ('curtida', 'Curtiu o post do sorteio', lambda: sorteio.curtidas.contem(client, uid)),
        ('repost', 'Repostou o post fixado', lambda: sorteio.reposts.contem(client, uid)),
        ('seguindo', f'Segue @{sorteio.config["perfil"]}', lambda: segue_perfil(client, uid)),
    ]
    for chave, nome, checar in etapas:
        try:
            ok, detalhe = await checar()
        except ErroX as exc:
            ok, detalhe = None, str(exc)
        except (httpx.RequestError, ValueError, KeyError) as exc:
            ok, detalhe = None, f'Falha de comunicação com o X ({type(exc).__name__}).'
        regras.append({'regra': chave, 'nome': nome, 'ok': ok, 'detalhe': detalhe})
        if ok is False:
            break
    return regras


async def proximo_ganhador(client, max_candidatos=60):
    """Confere candidatos em ordem ate completar todos os ganhadores configurados."""
    if sorteio.candidato:
        raise HTTPException(409, 'Decida sobre o candidato atual antes de continuar.')
    verificados = 0
    novos = []

    def resumo():
        if not novos:
            return ''
        nomes = ', '.join('@' + (g['user'].get('username') or g['user']['id']) for g in novos)
        return f'Sorteados agora: {nomes}. '

    while len(sorteio.ganhadores) < sorteio.config['ganhadores'] and sorteio.posicao < len(
        sorteio.ordem
    ):
        if verificados >= max_candidatos:
            return {
                'mensagem': resumo()
                + f'{verificados} candidatos verificados. Clique novamente para continuar.'
            }
        participante = sorteio.participantes[sorteio.ordem[sorteio.posicao]]
        regras = await verificar(client, participante)
        falha = next((r for r in regras if r['ok'] is None), None)
        if falha:
            raise HTTPException(
                502,
                resumo() + f'Sorteio pausado: não foi possível consultar "{falha["nome"]}" '
                f'no X. {falha["detalhe"]} Corrija e clique em Sortear ganhador de novo.',
            )
        sorteio.posicao += 1
        verificados += 1
        registro = {
            **participante,
            'posicao_sorteada': sorteio.posicao,
            'regras': regras,
            'chances': sorteio.pesos.get(participante['user']['id']),
            'verificado_em': time.time(),
        }
        if any(r['ok'] is False for r in regras):
            sorteio.desclassificados.append(
                {**registro, 'motivo': 'Regra não cumprida ou não confirmada'}
            )
            sorteio.salvar()
            continue
        ganhador = {**registro, 'confirmacao': 'automatica'}
        sorteio.ganhadores.append(ganhador)
        novos.append(ganhador)
        sorteio.salvar()
    if len(sorteio.ganhadores) >= sorteio.config['ganhadores']:
        return {
            'mensagem': resumo()
            + f'{len(sorteio.ganhadores)} de {sorteio.config["ganhadores"]} ganhadores sorteados.'
        }
    return {'mensagem': resumo() + 'Não há mais participantes elegíveis na ordem sorteada.'}


class ConfigSorteio(BaseModel):
    post: str = Field(default_factory=lambda: os.getenv('SORTEIO_POST', ''))
    perfil: str = Field(default_factory=lambda: os.getenv('SORTEIO_PERFIL', ''))
    post_fixado: str = Field(default_factory=lambda: os.getenv('SORTEIO_POST_FIXADO', ''))
    ganhadores: int = Field(1, ge=1, le=50)
    max_paginas_seguindo: int = Field(3, ge=1, le=20)


class Decisao(BaseModel):
    aprovar: bool
    motivo: str = Field('', max_length=300)


async def executar(request, acao):
    """Serializa operacoes e traduz falhas do X em respostas HTTP."""
    exigir_live(request)
    if sorteio.lock.locked():
        raise HTTPException(409, 'Outra operação do sorteio está em andamento.')
    async with sorteio.lock:
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                return await acao(client)
        except LimiteX as exc:
            raise HTTPException(429, str(exc)) from None
        except (ErroX, ValueError) as exc:
            raise HTTPException(400 if isinstance(exc, ValueError) else 502, str(exc)) from None
        except httpx.RequestError as exc:
            raise HTTPException(502, f'Falha de conexão com o X ({type(exc).__name__}).') from None


@router.get('/padrao')
async def padrao():
    return ConfigSorteio().model_dump()


@router.get('/estado')
async def estado():
    return sorteio.estado()


@router.post('/configurar')
async def configurar(request: Request, cfg: ConfigSorteio):
    if sorteio.ordem and not (
        sorteio.config and extrair_post_id_seguro(cfg.post) == sorteio.config['post_id']
    ):
        raise HTTPException(
            409, 'Há um sorteio em andamento para outro post. Reinicie a rodada antes.'
        )
    await executar(
        request,
        lambda client: configurar_sorteio(
            client, cfg.post, cfg.perfil, cfg.post_fixado, cfg.ganhadores, cfg.max_paginas_seguindo
        ),
    )
    return sorteio.estado()


def extrair_post_id_seguro(texto):
    try:
        return extrair_post_id(texto)
    except ValueError:
        return None


@router.post('/participantes')
async def participantes(request: Request):
    exigir_config()
    novos = await executar(request, coletar_comentarios)
    return {'novos_comentarios': novos, **sorteio.estado()}


@router.post('/iniciar')
async def iniciar(request: Request):
    """Encerra a participacao no clique: coleta final e corte por horario."""
    exigir_config()
    corte = datetime.now(timezone.utc)
    await executar(request, coletar_comentarios)
    async with sorteio.lock:
        pesos = [(p['user']['id'], chances(p, corte)) for p in sorteio.elegiveis()]
        pesos = [(uid, peso) for uid, peso in pesos if peso > 0]
        if not pesos:
            raise HTTPException(409, 'Nenhum participante elegível até agora.')
        sorteio.reset_rodada()
        sorteio.encerramento = corte.timestamp()
        sorteio.semente = secrets.token_hex(16)
        sorteio.pesos = dict(pesos)
        sorteio.ordem = ordem_ponderada(pesos, sorteio.semente)
        sorteio.iniciado_em = time.time()
        sorteio.arquivo = RESULTADOS_DIR / time.strftime('sorteio-%Y%m%d-%H%M%S.json')
        sorteio.salvar()
    return sorteio.estado()


@router.post('/proximo')
async def proximo(request: Request):
    exigir_config()
    if not sorteio.ordem:
        raise HTTPException(409, 'Inicie o sorteio primeiro.')
    resultado = await executar(request, proximo_ganhador)
    return {**resultado, **sorteio.estado()}


@router.post('/decidir')
async def decidir(request: Request, decisao: Decisao):
    exigir_live(request)
    async with sorteio.lock:
        if not sorteio.candidato:
            raise HTTPException(409, 'Não há candidato aguardando decisão.')
        registro = {**sorteio.candidato, 'decidido_em': time.time(), 'motivo': decisao.motivo}
        if decisao.aprovar:
            sorteio.ganhadores.append({**registro, 'confirmacao': 'manual'})
        else:
            sorteio.desclassificados.append(
                {**registro, 'motivo': decisao.motivo or 'Desclassificado manualmente'}
            )
        sorteio.candidato = None
        sorteio.salvar()
    return sorteio.estado()


@router.get('/login', include_in_schema=False)
async def entrar(request: Request):
    """Inicia o OAuth 2.0 com PKCE; a senha e digitada somente na pagina do X."""
    exigir_live(request)
    if not os.getenv('X_CLIENT_ID'):
        raise HTTPException(
            409, 'Preencha X_CLIENT_ID (e X_CLIENT_SECRET, se houver) no .env e reinicie.'
        )
    agora = time.time()
    for chave in [k for k, v in oauth_pendentes.items() if v['criado'] < agora - 600]:
        oauth_pendentes.pop(chave)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    oauth_pendentes[state] = {'verifier': verifier, 'criado': agora}
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    )
    url = httpx.URL(
        'https://x.com/i/oauth2/authorize',
        params={
            'response_type': 'code',
            'client_id': os.environ['X_CLIENT_ID'],
            'redirect_uri': redirect_uri(),
            'scope': ESCOPOS,
            'state': state,
            'code_challenge': challenge,
            'code_challenge_method': 'S256',
        },
    )
    return RedirectResponse(str(url))


def voltar(status, motivo=''):
    return RedirectResponse(
        '/sorteio?' + str(httpx.QueryParams({'login': status, 'motivo': motivo}))
    )


@router.get('/callback', include_in_schema=False)
async def callback(request: Request, state: str = '', code: str = '', error: str = ''):
    pendente = oauth_pendentes.pop(state, None)
    if error:
        return voltar('erro', 'Autorização cancelada ou negada no X.')
    if not pendente or not code or pendente['criado'] < time.time() - 600:
        return voltar('erro', 'Login expirado ou inválido. Clique em "Entrar com X" de novo.')
    dados = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': redirect_uri(),
        'code_verifier': pendente['verifier'],
        'client_id': os.environ['X_CLIENT_ID'],
    }
    segredo = os.getenv('X_CLIENT_SECRET')
    auth = (os.environ['X_CLIENT_ID'], segredo) if segredo else None
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(API + '/oauth2/token', data=dados, auth=auth)
            if response.status_code >= 400:
                return voltar(
                    'erro',
                    f'X recusou a troca do código (HTTP {response.status_code}). '
                    'Confira Client ID/Secret e o endereço de retorno no portal.',
                )
            token = response.json()
            eu = (await chamar_x(client, '/users/me', None, token['access_token'])).get('data', {})
    except (httpx.HTTPError, ErroX, LimiteX, KeyError, ValueError) as exc:
        return voltar('erro', f'Falha ao concluir o login ({type(exc).__name__}).')
    login.clear()
    login.update(
        token=token['access_token'],
        expira_em=time.time() + float(token.get('expires_in', 7200)),
        username=eu.get('username'),
        user_id=eu.get('id'),
    )
    if sorteio.curtidas:
        sorteio.curtidas.bloqueio = None
    return voltar('ok')


@router.post('/logout')
async def sair():
    login.clear()
    return {'ok': True}
