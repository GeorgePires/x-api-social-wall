(() => {
  const status = document.getElementById('contador-status');
  const botao = document.getElementById('contador-botao');
  const aviso = document.getElementById('contador-aviso');
  let ativo = false;

  function desenhar(estado) {
    ativo = estado.ativo;
    const s = Math.max(0, Math.ceil((estado.alvo - estado.agora) / 1000));
    const tempo = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
      .map((n) => String(n).padStart(2, '0'))
      .join(':');
    status.textContent =
      (s ? 'Faltam ' + tempo : 'Virou! Feliz ' + estado.ano) +
      (ativo ? ' · No telão agora' : ' · Fora do telão');
    botao.textContent = ativo ? 'Tirar do telão' : 'Mostrar no telão';
    botao.classList.toggle('primary', !ativo);
    botao.disabled = false;
    aviso.textContent = estado.hora_oficial
      ? 'Sincronizado com o horário de Brasília: ' +
        new Date(estado.agora).toLocaleTimeString('pt-BR', { timeZone: 'America/Sao_Paulo' })
      : 'Sem acesso à hora oficial: usando o relógio deste computador. Confira se ele está certo.';
  }

  async function pedir(caminho, opcoes) {
    try {
      const resposta = await fetch(caminho, { cache: 'no-store', ...opcoes });
      if (!resposta.ok) throw new Error();
      desenhar(await resposta.json());
    } catch (erro) {
      status.textContent = 'Sem conexão com a aplicação.';
      botao.disabled = false;
    }
  }

  botao.onclick = () => {
    botao.disabled = true;
    pedir('/contador', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ativo: !ativo }),
    });
  };
  pedir('/contador/estado');
  setInterval(() => pedir('/contador/estado'), 1000);
})();
