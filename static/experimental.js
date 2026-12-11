(() => {
  if (!['personalizado', 'teste'].includes(new URLSearchParams(location.search).get('visual')))
    return;
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = '/static/experimental.css';
  document.head.append(css);
  document.body.classList.add('visual-test');
  const somenteImagem = new URLSearchParams(location.search).get('fundo') === 'imagem';
  const retry = document.createElement('button');
  retry.className = 'background-video-retry';
  retry.textContent = 'Iniciar vídeo de fundo';
  retry.hidden = true;
  document.body.append(retry);
  let fundoAtual = '',
    video = null;

  function trocarVideo(opcao) {
    const novo = document.createElement('video');
    novo.className = 'projection-background-video';
    novo.muted = true;
    novo.defaultMuted = true;
    novo.autoplay = true;
    novo.loop = true;
    novo.playsInline = true;
    novo.preload = 'auto';
    novo.setAttribute('aria-hidden', 'true');
    novo.style.opacity = '0';
    novo.poster = opcao.imagem;
    novo.src = opcao.video;
    novo.addEventListener(
      'playing',
      () => {
        retry.hidden = true;
        novo.style.opacity = '1';
        const antigo = video;
        video = novo;
        if (antigo) setTimeout(() => antigo.remove(), 900);
      },
      { once: true },
    );
    novo.addEventListener('error', () => {
      novo.remove();
      console.warn('O vídeo de fundo não carregou. Mantendo o fundo atual.');
    });
    if (video && video.isConnected) video.after(novo);
    else document.body.prepend(novo);
    retry.onclick = () => novo.play().catch(() => (retry.hidden = false));
    novo.play().catch(() => {
      if (!novo.error) retry.hidden = false;
    });
  }

  async function sincronizarFundo() {
    try {
      const resposta = await fetch('/fundo');
      if (!resposta.ok) return;
      const estado = await resposta.json();
      const opcao = estado.opcoes.find((o) => o.id === estado.atual);
      if (!opcao || opcao.video === fundoAtual) return;
      fundoAtual = opcao.video;
      document.body.style.backgroundImage = `url('${opcao.imagem}')`;
      if (!somenteImagem) trocarVideo(opcao);
    } catch (erro) {
      console.warn('Sem conexão para consultar o fundo. Mantendo o atual.');
    }
  }
  sincronizarFundo();
  setInterval(sincronizarFundo, 2000);
  const STEP_MS = 10000;
  const FADE_MS = 800;
  const MAX_CARDS = 2;
  let cards = [],
    nextIndex = 0;

  function postKey(post) {
    return post.id || JSON.stringify(post);
  }
  function area() {
    const margin = 16;
    return {
      left: margin,
      top: Math.min(128, innerHeight * 0.18),
      right: innerWidth - margin,
      bottom: innerHeight - Math.min(80, innerHeight * 0.12),
    };
  }
  function slotBox(slot) {
    const box = area();
    const gap = 24;
    if (box.right - box.left >= box.bottom - box.top) {
      const mid = (box.left + box.right) / 2;
      return slot === 0 ? { ...box, right: mid - gap / 2 } : { ...box, left: mid + gap / 2 };
    }
    const mid = (box.top + box.bottom) / 2;
    return slot === 0 ? { ...box, bottom: mid - gap / 2 } : { ...box, top: mid + gap / 2 };
  }
  function fit(card) {
    const box = slotBox(Number(card.dataset.slot));
    card.style.maxWidth = box.right - box.left + 'px';
    card.style.maxHeight = box.bottom - box.top + 'px';
    card.style.setProperty('--slot-h', box.bottom - box.top + 'px');
    card.style.setProperty('--slot-w', box.right - box.left + 'px');
    return box;
  }
  function place(card) {
    const box = fit(card);
    const maxX = Math.max(box.left, box.right - card.offsetWidth);
    const maxY = Math.max(box.top, box.bottom - card.offsetHeight);
    card.style.left = box.left + Math.random() * (maxX - box.left) + 'px';
    card.style.top = box.top + Math.random() * (maxY - box.top) + 'px';
  }
  function clamp(card) {
    const box = fit(card);
    const maxX = Math.max(box.left, box.right - card.offsetWidth);
    const maxY = Math.max(box.top, box.bottom - card.offsetHeight);
    const x = Math.min(Math.max(parseFloat(card.style.left) || box.left, box.left), maxX);
    const y = Math.min(Math.max(parseFloat(card.style.top) || box.top, box.top), maxY);
    card.style.left = x + 'px';
    card.style.top = y + 'px';
  }
  const watcher = new ResizeObserver((entries) => entries.forEach((e) => clamp(e.target)));
  function removeCard(card) {
    cards = cards.filter((c) => c !== card);
    card.classList.remove('card-in');
    card.classList.add('card-out');
    watcher.unobserve(card);
    setTimeout(() => card.remove(), FADE_MS);
  }
  function addCard(post, slot) {
    const card = document.createElement('div');
    const content = postNodes(post);
    card.className = 'stage tweet-card';
    card.classList.toggle('with-media', content.length > 3);
    card.dataset.key = postKey(post);
    card.dataset.slot = slot;
    card.replaceChildren(...content);
    document.body.append(card);
    place(card);
    cards.push(card);
    watcher.observe(card);
    card.getBoundingClientRect();
    card.classList.add('card-in');
  }
  function pickNext(list) {
    const visible = new Set(cards.map((c) => c.dataset.key));
    for (let i = 0; i < list.length; i++) {
      const post = list[(nextIndex + i) % list.length];
      if (!visible.has(postKey(post))) {
        nextIndex = (nextIndex + i + 1) % list.length;
        return post;
      }
    }
    return null;
  }
  function sync() {
    const list = typeof posts !== 'undefined' ? posts : [];
    const approved = new Set(list.map(postKey));
    for (const card of [...cards]) if (!approved.has(card.dataset.key)) removeCard(card);
    document.body.classList.toggle('dual-active', list.length > 0);
    if (list.length && !cards.length) step();
  }
  function step() {
    const list = typeof posts !== 'undefined' ? posts : [];
    if (!list.length) return;
    const post = pickNext(list);
    if (!post) return;
    const staying = cards.length >= MAX_CARDS ? cards[1] : cards[0];
    const slot = staying ? 1 - Number(staying.dataset.slot) : Math.round(Math.random());
    if (cards.length >= MAX_CARDS) {
      removeCard(cards[0]);
      setTimeout(() => addCard(post, slot), FADE_MS);
    } else {
      addCard(post, slot);
    }
  }

  setInterval(step, STEP_MS);
  setInterval(sync, 1000);
  window.addEventListener('resize', () => cards.forEach(clamp));
  css.onload = () => {
    const brand = document.querySelector('header .brand');
    if (brand) {
      const bounds = brand.getBoundingClientRect();
      brand.style.width = bounds.width + 'px';
      brand.style.height = bounds.height + 'px';
      const logo = document.createElement('img');
      logo.src = '/static/logo-lakraya-1ano.webp';
      logo.alt = 'Lakraya 1 ano';
      logo.style.cssText = 'display:block;width:100%;height:100%;object-fit:contain;';
      brand.replaceChildren(logo);
    }
    sync();
  };
})();
