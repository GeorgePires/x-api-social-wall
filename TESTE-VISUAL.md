# Teste visual reversível — 10/10/2026

Abra **http://127.0.0.1:8000/telao?visual=teste** para experimentar.
A versão normal permanece em **http://127.0.0.1:8000/telao**.
O painel de moderação não foi alterado. O experimento não é uma versão definitiva.

O fundo usa a imagem fornecida, centralizada com `background-size: cover`, mantendo
a proporção e preenchendo o viewport. Dependendo do formato da tela, partes das bordas
da imagem serão recortadas. A imagem original não foi editada.

O código encontrado alternava os posts a cada 10 segundos, sem animação de entrada/saída.
Esse intervalo e a ordem dos posts foram preservados. Somente o experimento acrescenta
fade de entrada/saída, repetido inclusive quando há um único post aprovado. As posições
são sorteadas por regiões embaralhadas, evitando repetição de uma região antes de visitar
as outras oito. Em telas pequenas, a área útil de movimento diminui para manter o card visível.
Cards usam fundo escuro para leitura sobre as letras brancas da imagem. Anexos continuam disponíveis.

## Arquivos

- Alterado: `static/telao.html` (carregamento do script condicional).
- Adicionados: `static/experimental.js`, `static/experimental.css`, `static/experimental-background.png`.
- Documentação e rollback: `TESTE-VISUAL.md`, `restaurar-visual.ps1`.
- Snapshot anterior: `backups/antes-teste-visual-20261010/`.

O snapshot contém o código e os arquivos estáticos anteriores. `.env`, ambiente Python,
credenciais e dados em memória não foram copiados nem alterados por este teste.

## Voltar à versão anterior

Para comparar sem mudar arquivos, remova `?visual=teste` da URL.

Para restaurar o HTML original integralmente, execute no PowerShell, na pasta do projeto:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\restaurar-visual.ps1
```

O script verifica os hashes do backup e da edição antes de restaurar. Se alguém editar
o HTML depois deste teste, ele interrompe para evitar sobrescrever trabalho posterior.
Ele preserva o backup e deixa os três arquivos experimentais inativos. Eles podem ser
arquivados após a decisão. Atualize a página com Ctrl+F5; não é necessário reiniciar a API.
