const $ = (id) => document.getElementById(id);
let posts = [],
  current = 0,
  shown = '';
function node(tag, text, cls) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
function show() {
  if (!posts.length) {
    $('stage').classList.remove('with-media');
    $('stage').replaceChildren(node('div', 'Aguardando posts aprovados.', 'empty'));
    $('position').textContent = '';
    shown = '';
    return;
  }
  current %= posts.length;
  const post = posts[current],
    signature = JSON.stringify(post);
  $('position').textContent = `${current + 1} / ${posts.length}`;
  if (signature === shown) return;
  shown = signature;
  const content = postNodes(post);
  $('stage').replaceChildren(...content);
  $('stage').classList.toggle('with-media', content.length > 3);
}
function postNodes(post) {
  const author = node('div', '', 'author'),
    user = post.author || {};
  author.append(node('span', (user.name || '?').slice(0, 1), 'avatar'));
  if (/^https:\/\/pbs\.twimg\.com\//.test(user.profile_image_url || '')) {
    const img = document.createElement('img');
    img.className = 'avatar';
    img.alt = '';
    img.src = user.profile_image_url;
    img.referrerPolicy = 'no-referrer';
    img.onerror = () => img.replaceWith(node('span', (user.name || '?').slice(0, 1), 'avatar'));
    author.replaceChildren(img);
  }
  const info = node('div', '');
  info.append(
    node('strong', user.name || 'Autor não disponível'),
    node('small', user.username ? '@' + user.username : ''),
  );
  author.append(info);
  const content = [
    author,
    node('p', post.text || '', 'message'),
    node('div', (post.hashtags || []).map((t) => '#' + t).join(' '), 'tags'),
  ];
  const gallery = renderPostMedia(post);
  if (gallery.childElementCount) content.push(gallery);
  return content;
}
async function refresh() {
  try {
    const [response, status] = await Promise.all([fetch('/aprovados'), fetch('/health')]);
    if (!response.ok || !status.ok) throw new Error();
    posts = await response.json();
    const health = await status.json();
    $('query').textContent =
      health.mode === 'demo' ? 'DEMONSTRAÇÃO • COLETA DESATIVADA' : 'AO VIVO • X';
    $('connection').textContent = health.ultimo_erro ? 'Coleta temporariamente indisponível' : '';
    show();
  } catch (error) {
    $('connection').textContent = 'Sem conexão • exibindo último conteúdo recebido';
  }
  setTimeout(refresh, 2000);
}
$('fullscreen').onclick = async () => {
  try {
    await document.documentElement.requestFullscreen();
  } catch (error) {
    $('connection').textContent = 'Use F11 para tela cheia.';
  }
};
document.addEventListener('fullscreenchange', () => {
  $('fullscreen').hidden = !!document.fullscreenElement;
});
setInterval(() => {
  if (posts.length) {
    current = (current + 1) % posts.length;
    show();
  }
}, 10000);
refresh();
