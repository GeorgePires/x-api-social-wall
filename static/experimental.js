(() => {
  if (!['personalizado', 'teste'].includes(new URLSearchParams(location.search).get('visual')))
    return;
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = '/static/experimental.css';
  document.head.append(css);
  document.body.classList.add('visual-test');
  if (new URLSearchParams(location.search).get('fundo') !== 'imagem') {
    const video = document.createElement('video');
    video.className = 'projection-background-video';
    video.muted = true;
    video.defaultMuted = true;
    video.autoplay = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = 'auto';
    video.setAttribute('aria-hidden', 'true');
    video.src = '/static/background-coisas-quentes.mp4';
    const retry = document.createElement('button');
    retry.className = 'background-video-retry';
    retry.textContent = 'Iniciar vídeo de fundo';
    retry.hidden = true;
    retry.onclick = () =>
      video.play().catch(() => {
        retry.hidden = false;
      });
    video.addEventListener('playing', () => {
      retry.hidden = true;
    });
    video.addEventListener('error', () => {
      video.hidden = true;
      retry.hidden = true;
      console.warn('O vídeo de fundo não carregou. Mantendo o fundo com imagem.');
    });
    document.body.prepend(video);
    document.body.append(retry);
    video.play().catch(() => {
      if (!video.error) retry.hidden = false;
    });
  }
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
  function overlap(a, b, gap = 24) {
    const w = Math.min(a.x + a.w + gap, b.x + b.w + gap) - Math.max(a.x, b.x);
    const h = Math.min(a.y + a.h + gap, b.y + b.h + gap) - Math.max(a.y, b.y);
    return w > 0 && h > 0 ? w * h : 0;
  }
  function rectOf(card) {
    return {
      x: parseFloat(card.style.left),
      y: parseFloat(card.style.top),
      w: card.offsetWidth,
      h: card.offsetHeight,
    };
  }
  function place(card, others) {
    const box = area();
    const w = card.offsetWidth,
      h = card.offsetHeight;
    const maxX = Math.max(box.left, box.right - w);
    const maxY = Math.max(box.top, box.bottom - h);
    let best = null;
    for (let i = 0; i < 40; i++) {
      const spot = {
        x: box.left + Math.random() * (maxX - box.left),
        y: box.top + Math.random() * (maxY - box.top),
        w,
        h,
      };
      const cost = others.reduce((sum, other) => sum + overlap(spot, rectOf(other)), 0);
      if (!best || cost < best.cost) best = { ...spot, cost };
      if (cost === 0) break;
    }
    card.style.left = best.x + 'px';
    card.style.top = best.y + 'px';
  }
  function clamp(card) {
    const box = area();
    const x = Math.min(
      parseFloat(card.style.left),
      Math.max(box.left, box.right - card.offsetWidth),
    );
    const y = Math.min(
      parseFloat(card.style.top),
      Math.max(box.top, box.bottom - card.offsetHeight),
    );
    card.style.left = Math.max(box.left, x) + 'px';
    card.style.top = Math.max(box.top, y) + 'px';
  }
  function removeCard(card) {
    cards = cards.filter((c) => c !== card);
    card.classList.remove('card-in');
    card.classList.add('card-out');
    setTimeout(() => card.remove(), FADE_MS);
  }
  function addCard(post) {
    const card = document.createElement('div');
    const content = postNodes(post);
    card.className = 'stage tweet-card';
    card.classList.toggle('with-media', content.length > 3);
    card.dataset.key = postKey(post);
    card.replaceChildren(...content);
    document.body.append(card);
    place(card, cards);
    cards.push(card);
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
    if (cards.length >= MAX_CARDS) removeCard(cards[0]);
    addCard(post);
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
