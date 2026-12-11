const $ = (id) => document.getElementById(id);
let busy = false;
async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      typeof body.detail === 'string' ? body.detail : 'Dados inválidos ou falha na aplicação.',
    );
  return body;
}
const post = (path, data) =>
  api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: data ? JSON.stringify(data) : undefined,
  });
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function link(text, href) {
  const a = el('a', text);
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}
const hora = (ts) => (ts ? new Date(ts * 1000).toLocaleString('pt-BR') : '—');

function author(user) {
  const row = el('div', '', 'author');
  const info = el('div');
  info.append(
    el('strong', user.name || 'Sem nome'),
    el('small', user.username ? '@' + user.username : user.id),
  );
  if (user.profile_image_url && /^https:\/\/pbs\.twimg\.com\//.test(user.profile_image_url)) {
    const img = el('img', '', 'avatar');
    img.src = user.profile_image_url;
    img.alt = '';
    img.referrerPolicy = 'no-referrer';
    row.append(img);
  } else row.append(el('span', (user.name || '?').slice(0, 1), 'avatar'));
  row.append(info);
  return row;
}
function card(p, cls) {
  const box = el('article', '', 'post ' + (cls || ''));
  box.append(author(p.user), el('p', p.comentario.text, 'message'));
  const rules = el('ul', '', 'rules');
  for (const r of p.regras || []) {
    const li = el('li');
    const icon = r.ok === true ? '✅' : r.ok === false ? '❌' : '⚠️';
    const txt = el('div');
    txt.append(el('span', r.nome));
    if (r.detalhe) txt.append(el('small', r.detalhe));
    li.append(el('span', icon), txt);
    rules.append(li);
  }
  box.append(rules);
  const meta = el(
    'div',
    `Posição sorteada: ${p.posicao_sorteada}` +
      (p.chances ? ` · ${p.chances} ${p.chances > 1 ? 'chances' : 'chance'}` : '') +
      (p.confirmacao ? ` · confirmação ${p.confirmacao}` : '') +
      (p.motivo ? ` · ${p.motivo}` : ''),
    'meta',
  );
  box.append(meta, link('Ver comentário no X ↗', 'https://x.com/i/status/' + p.comentario.id));
  if (p.user.username) box.append(link('Ver perfil ↗', 'https://x.com/' + p.user.username));
  return box;
}

function renderLogin(s) {
  const box = $('login-box'),
    l = s.login,
    perfil = s.conta ? '@' + s.conta.username : 'o perfil oficial';
  box.replaceChildren(el('strong', 'Curtidas:'));
  if (!l.oauth_configurado) {
    box.append(
      el(
        'span',
        'para conferir automaticamente, preencha X_CLIENT_ID no .env e reinicie (veja o README). Sem isso, a curtida é conferida manualmente.',
        'warn',
      ),
    );
    return;
  }
  if (l.username) {
    box.append(
      el(
        'span',
        `✔ conectado como @${l.username} até ${new Date(l.expira_em * 1000).toLocaleTimeString('pt-BR')}`,
        'tag-ok',
      ),
    );
    if (s.conta && !l.conta_certa)
      box.append(
        el(
          'span',
          `⚠ não é ${perfil}: o X só mostra as curtidas ao autor do post. Saia e entre com ${perfil}.`,
          'warn',
        ),
      );
    const out = el('button', 'Sair');
    out.type = 'button';
    out.onclick = () => act(() => post('/sorteio/logout'), 'Saindo…');
    box.append(out);
  } else {
    const a = el('a', `Entrar com X como ${perfil}`, 'button primary');
    a.href = '/sorteio/login';
    box.append(
      a,
      el(
        'span',
        'Você será levado ao site do X para fazer login e autorizar. A senha não passa pelo app.',
      ),
    );
  }
}

function renderSummary(s) {
  const box = $('summary');
  box.replaceChildren();
  if (!s.config) {
    box.append(
      el(
        'span',
        '⚠ Sorteio não configurado: abra ⚙ Configurações e clique em “Salvar e validar no X”.',
        'warn',
      ),
    );
    return;
  }
  box.append(
    el(
      'span',
      `✔ @${s.config.perfil} · ${s.config.ganhadores} ${s.config.ganhadores > 1 ? 'ganhadores' : 'ganhador'}`,
      'tag-ok',
    ),
  );
  box.append(
    s.login.username && s.login.conta_certa
      ? el(
          'span',
          `✔ curtidas automáticas (conectado até ${new Date(s.login.expira_em * 1000).toLocaleTimeString('pt-BR')})`,
          'tag-ok',
        )
      : el('span', '⚠ curtidas: conferência manual (faça o login em ⚙ Configurações)', 'warn'),
  );
  box.append(
    el(
      'span',
      s.ultima_coleta
        ? `${s.total_elegiveis} elegíveis na última prévia`
        : 'participantes coletados ao iniciar',
    ),
  );
}

function toggleSettings(open) {
  $('settings').hidden = !open;
  $('settings-toggle').setAttribute('aria-expanded', String(open));
}
$('settings-toggle').onclick = () => toggleSettings($('settings').hidden);

function render(s) {
  renderLogin(s);
  renderSummary(s);
  const form = $('config');
  const info = $('config-info');
  info.replaceChildren();
  if (s.config && s.conta) {
    info.append(
      el(
        'div',
        `✔ @${s.conta.username} · ${s.conta.public_metrics?.followers_count ?? '?'} seguidores · ` +
          `post do sorteio com ${s.posts[s.config.post_id]?.public_metrics?.like_count ?? '?'} curtidas · ` +
          `post fixado com ${s.posts[s.config.post_fixado_id]?.public_metrics?.retweet_count ?? '?'} reposts`,
      ),
    );
    for (const aviso of s.avisos) info.append(el('div', '⚠ ' + aviso, 'warn'));
    if (document.activeElement?.form !== form) form.ganhadores.value = s.config.ganhadores;
  }
  $('c-total').textContent = s.config ? s.total_comentaristas : '—';
  $('c-ok').textContent = s.config ? s.total_elegiveis : '—';
  $('c-last').textContent = s.ultima_coleta
    ? new Date(s.ultima_coleta * 1000).toLocaleTimeString('pt-BR')
    : '—';
  const people = $('people');
  people.replaceChildren();
  for (const p of s.participantes) {
    const row = el('div', '', 'person');
    row.append(
      el('strong', '@' + (p.user.username || p.user.id)),
      el(
        'span',
        p.marcacoes.length
          ? `✔ ${p.marcacoes.length} ${p.marcacoes.length > 1 ? 'chances' : 'chance'} · marcou ` +
              p.marcacoes.map((m) => '@' + m).join(', ')
          : '✖ sem marcação',
        p.marcacoes.length ? 'tag-ok' : 'tag-no',
      ),
      el('span', p.comentario.text, 'text'),
      link('↗', 'https://x.com/i/status/' + p.comentario.id),
    );
    people.append(row);
  }
  if (!s.participantes.length) people.append(el('p', 'Nenhum comentário coletado ainda.'));
  const listas = [
    s.curtidas && `curtidas carregadas ${s.curtidas.carregados}/${s.curtidas.total_x}`,
    s.reposts && `reposts carregados ${s.reposts.carregados}/${s.reposts.total_x}`,
  ]
    .filter(Boolean)
    .join(' · ');
  $('round').textContent = s.semente
    ? `Comentários de ${s.periodo.inicio ? new Date(s.periodo.inicio).toLocaleString('pt-BR') : 'publicação do post'} até ${hora(s.encerramento)} · ${s.total_ordem} participantes com ${s.total_chances} chances · ${s.posicao}/${s.total_ordem} candidatos conferidos · ${s.ganhadores.length}/${s.config.ganhadores} ganhadores · semente ${s.semente}` +
      (listas ? ' · ' + listas : '') +
      (s.arquivo ? ` · salvo em sorteios/${s.arquivo}` : '')
    : 'Rodada não iniciada.';
  const pending = $('pending');
  pending.replaceChildren();
  if (s.candidato) {
    const box = el('div', '', 'candidate');
    box.append(
      el('strong', 'Verificação inconclusiva — confira manualmente no X e decida:'),
      card(s.candidato),
    );
    const actions = el('div', '', 'actions');
    const ok = el('button', 'Confirmar como ganhador', 'primary'),
      no = el('button', 'Desclassificar e seguir');
    ok.onclick = () =>
      act(() => post('/sorteio/decidir', { aprovar: true, motivo: 'Conferido manualmente' }));
    no.onclick = () =>
      act(() =>
        post('/sorteio/decidir', {
          aprovar: false,
          motivo: 'Desclassificado na conferência manual',
        }),
      );
    actions.append(ok, no);
    box.append(actions);
    pending.append(box);
  }
  $('winners').replaceChildren(
    ...s.ganhadores.map((p, i) => {
      const c = card(p, 'winner');
      c.prepend(el('span', `🏆 GANHADOR ${i + 1}`, 'eyebrow'));
      return c;
    }),
  );
  if (!s.ganhadores.length) $('winners').append(el('div', 'Nenhum ganhador ainda.', 'empty'));
  $('dq-title').textContent = `Desclassificados (${s.desclassificados.length})`;
  $('dq').replaceChildren(...[...s.desclassificados].reverse().map((p) => card(p)));
  $('next').disabled =
    busy || !s.semente || !!s.candidato || s.ganhadores.length >= (s.config?.ganhadores || 0);
}

async function refresh() {
  try {
    render(await api('/sorteio/estado'));
  } catch (e) {
    $('notice').textContent = e.message;
  }
}
async function act(fn, label) {
  if (busy) return;
  busy = true;
  document.querySelectorAll('button').forEach((b) => (b.disabled = true));
  $('notice').textContent = label || 'Consultando o X…';
  try {
    const r = await fn();
    $('notice').textContent =
      r.mensagem ||
      (r.novos_comentarios !== undefined
        ? `${r.novos_comentarios} comentários novos encontrados.`
        : 'Pronto.');
    if (r.config !== undefined) render(r);
    else await refresh();
  } catch (e) {
    $('notice').textContent = e.message;
    await refresh();
  } finally {
    busy = false;
    document.querySelectorAll('button').forEach((b) => (b.disabled = false));
    await refresh();
  }
}

$('config').onsubmit = (e) => {
  e.preventDefault();
  const f = e.target;
  act(
    () =>
      post('/sorteio/configurar', {
        post: f.post.value,
        perfil: f.perfil.value,
        post_fixado: f.post_fixado.value,
        ganhadores: Number(f.ganhadores.value),
        max_paginas_seguindo: Number(f.max_paginas_seguindo.value),
      }),
    'Validando posts e perfil no X…',
  );
};
$('collect').onclick = () =>
  act(() => post('/sorteio/participantes'), 'Buscando comentários no X…');
$('start').onclick = () => {
  if (
    confirm(
      'Encerrar a participação agora? Valem só os comentários feitos até este momento. Se já houver uma rodada, ela sai da tela (o arquivo JSON anterior fica salvo).',
    )
  )
    act(() => post('/sorteio/iniciar'), 'Coleta final dos comentários e embaralhamento…');
};
$('next').onclick = () =>
  act(() => post('/sorteio/proximo'), 'Sorteando e conferindo regras no X…');

setInterval(() => {
  if (!busy) refresh();
}, 60000);

(async () => {
  const q = new URLSearchParams(location.search);
  if (q.get('login')) {
    $('notice').textContent =
      q.get('login') === 'ok'
        ? 'Login concluído: as curtidas serão conferidas automaticamente.'
        : q.get('motivo') || 'Falha no login.';
    history.replaceState(null, '', '/sorteio');
  }
  try {
    const [health, defaults, s] = await Promise.all([
      api('/health'),
      api('/sorteio/padrao'),
      api('/sorteio/estado'),
    ]);
    $('mode').textContent =
      health.mode === 'live' ? '● X · MODO REAL' : '● DEMONSTRAÇÃO · sorteio indisponível';
    const f = $('config');
    const cfg = s.config;
    f.post.value = cfg ? 'https://x.com/i/status/' + cfg.post_id : defaults.post;
    f.perfil.value = cfg ? cfg.perfil : defaults.perfil;
    f.post_fixado.value = cfg
      ? 'https://x.com/i/status/' + cfg.post_fixado_id
      : defaults.post_fixado;
    if (cfg) f.max_paginas_seguindo.value = cfg.max_paginas_seguindo;
    render(s);
  } catch (e) {
    $('notice').textContent = e.message;
  }
})();
