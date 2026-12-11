# Vídeo na projeção personalizada

A projeção personalizada reproduz um visualizer do Lakraya 1 ano como fundo,
automaticamente, em loop e sem áudio. O vídeo cobre a tela com proporção
preservada e recorte nas bordas quando necessário. A logo do cabeçalho e os
posts continuam sobre o fundo.

- Vídeo: http://127.0.0.1:8000/telao?visual=personalizado
- Só a imagem parada: http://127.0.0.1:8000/telao?visual=personalizado&fundo=imagem

Atualize com Ctrl+F5. Se o navegador bloquear o autoplay, use
“Iniciar vídeo de fundo”. Se o vídeo não carregar, o fundo anterior continua.

## Trocar o fundo durante o evento

No painel de moderação (http://127.0.0.1:8000/), a área “Fundo do telão
personalizado” mostra um botão por vídeo. Um clique troca o fundo de todas as
projeções personalizadas abertas em até 2 segundos, com transição suave e sem
recarregar a página. O fundo escolhido fica em memória: ao reiniciar o app,
volta para “Todas as festas · com DJs”.

## Os fundos

Ficam em `static/fundos/`, cada um com um `.mp4` (1920×1080, 30 fps, loop
perfeito) e um `.jpg` usado como miniatura e imagem parada.

| Arquivo                            | Conteúdo                                                    |
| ---------------------------------- | ----------------------------------------------------------- |
| `todas-com-djs`                    | 40 s, as cinco festas com as fitas dos DJs e a hashtag      |
| `todas-sem-djs`                    | 40 s, as cinco festas só com as logos, maiores              |
| `lakraya-1ano`                     | 8 s, Lakraya #1 ano, preto e dourado                        |
| `coisas-quentes`                   | 8 s, Coisas Quentes, vermelho                               |
| `danca-que-passa`                  | 8 s, Dança Que Passa, roxo                                  |
| `baile-da-lakraya`                 | 8 s, Baile da Lakraya, laranja                              |
| `kobras-e-lakrayas`                | 8 s, Kobras & Lakrayas, preto e vermelho                    |
| `lakraya-todas-transicoes`         | 20 s, as cinco logos com a lacraia cromada, fundo branco    |
| `lakraya-1-ano-transicoes`         | 20 s, Lakraya #1 ano com a lacraia cromada, fundo branco    |
| `coisas-quentes-transicoes`        | 20 s, Coisas Quentes com a lacraia cromada, fundo branco    |
| `coisas-quentes-transicoes-cor`    | 20 s, Coisas Quentes com a lacraia cromada, fundo vermelho  |
| `danca-que-passa-transicoes-cor`   | 20 s, Dança Que Passa com a lacraia cromada, fundo roxo     |
| `baile-da-lakraya-transicoes`      | 20 s, Baile da Lakraya com a lacraia cromada, fundo branco  |
| `baile-da-lakraya-transicoes-cor`  | 20 s, Baile da Lakraya com a lacraia cromada, fundo laranja |
| `kobras-e-lakrayas-transicoes`     | 20 s, Kobras & Lakrayas com a lacraia cromada, fundo branco |
| `kobras-e-lakrayas-transicoes-cor` | 20 s, Kobras & Lakrayas com a lacraia cromada, fundo vinho  |

Nos sete primeiros, duas lacraias brancas grandes ondulam atrás da logo, uma de cada lado,
cortadas pelas bordas da tela. Cada logo pisca a versão chapada, acende a versão 3D, flutua com faíscas
subindo e queima ao sair, como no vídeo de referência do Coisas Quentes. Na
versão com DJs, as fitas são: Nardoleo, Transtorno e Kennedy (Coisas Quentes);
DJess, Fire e Luv e Sig (Dança Que Passa); Gejotta, Shodai e Boson (Baile da
Lakraya); Mesclado, Dark Yris e Lilith (Kobras & Lakrayas).

Para adicionar um fundo, coloque o `.mp4` e o `.jpg` com o mesmo nome em
`static/fundos/` e acrescente o par (nome do arquivo, título) na lista `FUNDOS`
do `app.py`.
