const $ = (id) => document.getElementById(id);
let view = 'pendentes',
  snapshot = '',
  health = null;
async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail || 'Falha na aplicação.');
  return body;
}
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function author(post) {
  const row = el('div', '', 'author'),
    user = post.author || {};
  const avatar = el('span', (user.name || '?').slice(0, 1), 'avatar');
  row.append(avatar);
  if (user.profile_image_url && /^https:\/\/pbs\.twimg\.com\//.test(user.profile_image_url)) {
    const image = el('img', '', 'avatar');
    image.src = user.profile_image_url;
    image.alt = '';
    image.referrerPolicy = 'no-referrer';
    image.onerror = () => image.replaceWith(avatar);
    avatar.replaceWith(image);
  }
  const info = el('div');
  info.append(
    el('strong', user.name || 'Autor não disponível'),
    el('small', user.username ? '@' + user.username : post.author_id || ''),
  );
  row.append(info);
  return row;
}
function render(posts) {
  const key = view + JSON.stringify(posts);
  if (snapshot === key) return;
  snapshot = key;
  $('posts').replaceChildren();
  if (!posts.length) {
    $('posts').append(
      el(
        'div',
        view === 'pendentes'
          ? 'Nenhum post pendente. Uma busca pode funcionar e retornar zero resultados.'
          : 'Nenhum post aprovado. Aprove um post para colocá-lo na projeção.',
        'empty',
      ),
    );
    return;
  }
  [...posts].reverse().forEach((post) => {
    const card = el('article', '', 'post');
    card.append(
      author(post),
      el('p', post.text || '', 'message'),
      el('div', (post.hashtags || []).map((tag) => '#' + tag).join(' '), 'tags'),
    );
    const gallery = renderPostMedia(post);
    if (gallery.childElementCount) card.append(gallery);
    card.append(
      el(
        'div',
        post.created_at
          ? new Date(post.created_at).toLocaleString('pt-BR')
          : 'Post de demonstração',
        'meta',
      ),
    );
    if (/^\d+$/.test(post.id)) {
      const link = el('a', 'Ver publicação no X ↗');
      link.href = 'https://x.com/i/status/' + post.id;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      card.append(link);
    }
    const detail = el('details');
    detail.append(el('summary', 'Ver dados recebidos'), el('pre', JSON.stringify(post, null, 2)));
    card.append(detail);
    if (view === 'pendentes') {
      const button = el('button', 'Aprovar para projeção →', 'primary');
      button.onclick = async () => {
        button.disabled = true;
        try {
          const result = await api('/aprovar/' + encodeURIComponent(post.id), { method: 'POST' });
          $('notice').textContent = result.ok
            ? 'Post aprovado para projeção.'
            : 'Este post já saiu da fila.';
          await refresh();
        } catch (error) {
          $('notice').textContent = error.message;
        } finally {
          button.disabled = false;
        }
      };
      card.append(button);
    }
    $('posts').append(card);
  });
}
async function refresh() {
  try {
    const selected = view;
    const [state, posts] = await Promise.all([api('/health'), api('/' + selected)]);
    health = state;
    $('mode').textContent = state.mode === 'demo' ? '● DEMONSTRAÇÃO' : '● X · MODO REAL';
    $('query').textContent = state.query;
    if (document.activeElement !== $('interval')) $('interval').value = String(state.interval);
    $('pending-count').textContent = state.pendentes;
    $('approved-count').textContent = state.aprovados;
    $('result-count').textContent = state.ultima_coleta ? state.ultimo_total : '—';
    $('last').textContent = state.ultima_coleta
      ? 'Último sucesso: ' + new Date(state.ultima_coleta * 1000).toLocaleTimeString('pt-BR')
      : 'Nenhuma consulta ao X concluída';
    $('status').textContent =
      state.ultimo_erro ||
      (state.mode === 'demo'
        ? 'Modo demo • coleta do X desativada'
        : state.moderacao_ativa === false
          ? 'Coleta da moderação desligada neste servidor (MODERACAO_ATIVA=false)'
          : state.coletando
            ? 'Consultando o X…'
            : state.ultima_coleta
              ? 'Coleta conectada • aguardando próximo ciclo'
              : 'Aguardando primeira consulta ao X');
    $('status').style.color = state.ultimo_erro ? '#ffba9e' : '';
    $('collect').disabled = state.coletando;
    if (selected === view) render(posts);
  } catch (error) {
    $('status').textContent =
      'Sem conexão com a aplicação. Verifique o terminal e reinicie se necessário.';
    $('status').style.color = '#ffba9e';
  }
}
$('collect').onclick = async () => {
  $('collect').disabled = true;
  try {
    const result = await api('/coletar', { method: 'POST' });
    $('notice').textContent = result.message;
  } catch (error) {
    $('notice').textContent = error.message;
  } finally {
    await refresh();
  }
};
$('interval').onchange = async () => {
  try {
    await api('/intervalo', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ seconds: Number($('interval').value) }),
    });
    $('notice').textContent =
      'Intervalo alterado para os próximos ciclos. A espera atual será respeitada.';
  } catch (error) {
    $('notice').textContent = error.message;
  }
};
for (const [id, value] of [
  ['pending-tab', 'pendentes'],
  ['approved-tab', 'aprovados'],
])
  $(id).onclick = () => {
    view = value;
    $('pending-tab').classList.toggle('active', view === 'pendentes');
    $('approved-tab').classList.toggle('active', view === 'aprovados');
    refresh();
  };
async function loop() {
  await refresh();
  setTimeout(loop, 2000);
}
loop();
