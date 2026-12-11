(() => {
  const grade = document.getElementById('fundos');
  const status = document.getElementById('fundo-status');
  let assinatura = '';

  function desenhar(estado) {
    const chave = JSON.stringify(estado);
    if (chave === assinatura) return;
    assinatura = chave;
    const atual = estado.opcoes.find((o) => o.id === estado.atual);
    status.textContent = atual ? 'No ar: ' + atual.nome : '';
    grade.replaceChildren(
      ...estado.opcoes.map((opcao) => {
        const botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'fundo';
        botao.setAttribute('aria-pressed', String(opcao.id === estado.atual));
        const img = document.createElement('img');
        img.src = opcao.imagem;
        img.alt = '';
        img.loading = 'lazy';
        const nome = document.createElement('span');
        nome.textContent = opcao.nome;
        botao.append(img, nome);
        botao.onclick = () => escolher(opcao, botao);
        return botao;
      }),
    );
  }

  async function escolher(opcao, botao) {
    grade.querySelectorAll('button').forEach((b) => (b.disabled = true));
    status.textContent = 'Trocando para ' + opcao.nome + '…';
    try {
      const resposta = await fetch('/fundo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: opcao.id }),
      });
      if (!resposta.ok) throw new Error();
      assinatura = '';
      desenhar(await resposta.json());
    } catch (erro) {
      status.textContent = 'Não foi possível trocar o fundo. Tente de novo.';
      grade.querySelectorAll('button').forEach((b) => (b.disabled = false));
      botao.focus();
    }
  }

  async function atualizar() {
    try {
      const resposta = await fetch('/fundo');
      if (resposta.ok) desenhar(await resposta.json());
    } catch (erro) {
      status.textContent = 'Sem conexão com a aplicação.';
    }
  }

  atualizar();
  setInterval(atualizar, 5000);
})();
