(() => {
  let quadro = null;

  function mostrar() {
    quadro = document.createElement('iframe');
    quadro.src = '/contador';
    quadro.title = 'Contador da virada';
    quadro.style.cssText =
      'position:fixed;inset:0;z-index:100;width:100%;height:100%;border:0;opacity:0;transition:opacity .8s';
    const atual = quadro;
    atual.onload = () => (atual.style.opacity = '1');
    document.body.append(atual);
  }

  function esconder() {
    const atual = quadro;
    quadro = null;
    atual.style.opacity = '0';
    setTimeout(() => atual.remove(), 900);
  }

  async function conferir() {
    try {
      const resposta = await fetch('/contador/estado', { cache: 'no-store' });
      if (!resposta.ok) return;
      const { ativo } = await resposta.json();
      if (ativo && !quadro) mostrar();
      if (!ativo && quadro) esconder();
    } catch (erro) {
      console.warn('Sem conexão para consultar o contador. Mantendo a tela atual.');
    }
  }
  conferir();
  setInterval(conferir, 1500);
})();
