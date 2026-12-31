(() => {
  const corpo = document.body;
  const relogio = document.getElementById('relogio');
  const CORES = ['#ff1fa2', '#0b6dff', '#12d8e8', '#25e07a', '#8a5bff', '#ffffff', '#ff7a1a'];
  const ensaio = Math.min(
    3600,
    Math.max(0, Number(new URLSearchParams(location.search).get('ensaio')) || 0),
  );
  // Hora oficial = base + performance.now(). Não usa o relógio do computador do telão.
  let base = null,
    oficial = false,
    alvo = 0,
    ano = '',
    texto = '';

  async function sincronizar() {
    try {
      const saida = performance.now();
      const resposta = await fetch('/contador/estado', { cache: 'no-store' });
      const chegada = performance.now();
      if (!resposta.ok) return;
      const estado = await resposta.json();
      const nova = estado.agora - (saida + chegada) / 2;
      const mudou = base === null || estado.hora_oficial !== oficial;
      if (mudou || (chegada - saida < 400 && Math.abs(nova - base) > 150)) base = nova;
      oficial = estado.hora_oficial;
      ano = String(estado.ano);
      if (!ensaio) alvo = estado.alvo;
      else if (!alvo) alvo = base + performance.now() + ensaio * 1000;
    } catch (erro) {
      console.warn('Sem conexão. O contador continua com a última hora oficial.');
    }
  }

  function criarGlifo(tipo) {
    const glifo = document.createElement('span');
    glifo.className = 'glifo';
    const nomes = tipo === ':' ? ['dois-pontos'] : Array.from({ length: 10 }, (_, n) => 'n' + n);
    for (const nome of nomes) {
      const img = document.createElement('img');
      img.src = `/static/virada/${nome}.webp`;
      img.alt = '';
      glifo.append(img);
    }
    return glifo;
  }

  function escrever(novo) {
    if (novo === texto) return;
    const forma = (t) => t.replace(/\d/g, '0');
    if (forma(novo) !== forma(texto)) {
      relogio.replaceChildren(...[...novo].map(criarGlifo));
      relogio.dataset.glifos = novo.length;
    }
    texto = novo;
    [...novo].forEach((caractere, i) => {
      const alvoImg = caractere === ':' ? 0 : Number(caractere);
      [...relogio.children[i].children].forEach((img, n) =>
        img.classList.toggle('no-ar', n === alvoImg),
      );
    });
    relogio.setAttribute('aria-label', novo);
  }

  function desenhar() {
    if (base === null || !alvo) return;
    const restam = Math.ceil((alvo - base - performance.now()) / 1000);
    const dois = (n) => String(n).padStart(2, '0');
    let fase = 'espera';
    if (restam <= 0) {
      fase = 'virada';
      escrever(ano);
    } else if (restam <= 10) {
      fase = 'dez';
      if (texto !== String(restam)) {
        escrever(String(restam));
        corpo.dataset.cor = restam % 3;
        relogio.style.animation = 'none';
        void relogio.offsetWidth;
        relogio.style.animation = '';
      }
    } else if (restam <= 60) {
      fase = 'minuto';
      escrever(dois(restam));
    } else {
      const h = Math.floor(restam / 3600);
      const resto = dois(Math.floor(restam / 60) % 60) + ':' + dois(restam % 60);
      escrever(h ? dois(h) + ':' + resto : resto);
    }
    if (corpo.dataset.fase === fase) return;
    corpo.dataset.fase = fase;
    if (fase === 'virada') festejar();
  }

  function festejar() {
    const tela = document.getElementById('confete');
    const ctx = tela.getContext('2d');
    const ajustar = () => {
      tela.width = innerWidth;
      tela.height = innerHeight;
    };
    ajustar();
    addEventListener('resize', ajustar);
    const acaso = (a, b) => a + Math.random() * (b - a);
    const escala = Math.max(0.6, innerHeight / 1080);
    const pecas = Array.from({ length: 260 }, (_, i) => {
      const lado = i % 2 ? 1 : 0;
      return {
        x: lado * innerWidth,
        y: innerHeight * acaso(0.75, 1),
        vx: (lado ? -1 : 1) * acaso(200, 1150) * escala,
        vy: -acaso(700, 1550) * escala,
        t: acaso(10, 24) * escala,
        giro: acaso(0, 6),
        vg: acaso(-7, 7),
        cor: CORES[i % CORES.length],
        garra: i % 5 === 0,
      };
    });
    let antes = performance.now();
    function quadro(agora) {
      const dt = Math.min(0.05, (agora - antes) / 1000);
      antes = agora;
      ctx.clearRect(0, 0, tela.width, tela.height);
      for (const p of pecas) {
        p.vy = Math.min(p.vy + 900 * escala * dt, 260 * escala);
        p.vx *= 1 - 0.9 * dt;
        p.x += (p.vx + Math.sin(p.giro) * 40) * dt;
        p.y += p.vy * dt;
        p.giro += p.vg * dt;
        if (p.y > tela.height + 40) {
          p.x = Math.random() * tela.width;
          p.y = -40;
          p.vx = 0;
        }
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.giro);
        ctx.fillStyle = p.cor;
        if (p.garra) {
          ctx.beginPath();
          ctx.moveTo(-p.t, p.t);
          ctx.quadraticCurveTo(-p.t * 0.8, -p.t, p.t * 1.2, -p.t);
          ctx.quadraticCurveTo(0, -p.t * 0.3, -p.t, p.t);
          ctx.fill();
        } else {
          ctx.scale(1, Math.cos(p.giro * 1.7));
          ctx.fillRect(-p.t / 2, -p.t / 3, p.t, p.t / 1.5);
        }
        ctx.restore();
      }
      requestAnimationFrame(quadro);
    }
    requestAnimationFrame(quadro);
  }

  const botao = document.getElementById('tela-cheia');
  const documentoTopo = window.top.document;
  botao.onclick = () => documentoTopo.documentElement.requestFullscreen().catch(() => {});
  const conferirTela = () => (botao.hidden = !!documentoTopo.fullscreenElement);
  documentoTopo.addEventListener('fullscreenchange', conferirTela);
  conferirTela();
  let ocioso;
  function movimento() {
    corpo.classList.remove('parado');
    clearTimeout(ocioso);
    ocioso = setTimeout(() => corpo.classList.add('parado'), 3000);
  }
  addEventListener('pointermove', movimento);
  movimento();

  document.getElementById('ensaio').hidden = !ensaio;
  sincronizar().then(desenhar);
  setInterval(sincronizar, 2000);
  setInterval(desenhar, 40);
})();
