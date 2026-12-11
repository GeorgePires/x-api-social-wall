# Vídeo na projeção personalizada

A projeção personalizada agora reproduz `COISAS QUENTES.mp4` automaticamente,
em loop e sem áudio. O vídeo cobre a tela com proporção preservada e recorte nas
bordas quando necessário. A logo do cabeçalho e os tweets continuam sobre o fundo.
As filas, aprovação, coleta e temporização dos tweets não foram alteradas.

- Vídeo: http://127.0.0.1:8000/telao?visual=personalizado
- Imagem anterior: http://127.0.0.1:8000/telao?visual=personalizado&fundo=imagem

Atualize com Ctrl+F5. O botão existente de projeção personalizada abre o vídeo.
Se o navegador bloquear o autoplay, use “Iniciar vídeo de fundo”. Se o arquivo
não carregar, a imagem anterior permanece como fundo.

Arquivos modificados: `static/experimental.js` e `static/experimental.css`.
Arquivo adicionado: `static/background-coisas-quentes.mp4` (cópia do original).

## Restaurar a implementação anterior ao vídeo

O backup foi feito antes de alterar os arquivos, em `backups/antes-video-20261018`.
Para restaurar somente essa mudança, execute na pasta do projeto:

```powershell
Copy-Item -LiteralPath '.\backups\antes-video-20261018\experimental.js' -Destination '.\static\experimental.js' -Force
Copy-Item -LiteralPath '.\backups\antes-video-20261018\experimental.css' -Destination '.\static\experimental.css' -Force
```

Esses comandos substituem as versões atuais dos dois arquivos. Se houver edições
posteriores, compare antes de restaurar. O vídeo permanece no disco, sem ser usado.
Não é necessário reiniciar a API; atualize a página.
