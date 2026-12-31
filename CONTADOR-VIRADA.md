# Contador da virada

Contagem regressiva do Réveillon Multicultural Lakrayas Stouradas, com a arte do evento.

- Só o contador: http://127.0.0.1:8000/contador
- No telão: no painel (http://127.0.0.1:8000/), área “Contador da virada”, botão
  “Mostrar no telão”. Ele cobre `/telao` e `/telao?visual=personalizado` em até 2 segundos.
  “Tirar do telão” volta aos posts.
- Ensaio: “Ensaiar a virada” abre uma contagem de 70 segundos em outra aba, sem mexer no
  telão. Para outra duração, use `/contador?ensaio=15` (segundos).

## O que aparece

1. Até faltar 1 minuto: logo, horas, minutos e segundos.
2. Último minuto: só os segundos, grandes.
3. Últimos 10 segundos: o número toma a tela e o fundo muda de cor a cada segundo.
4. Meia-noite: “Feliz ano novo 2027” com confete e a tela piscando em
   negativo (3 vezes por segundo), até alguém tirar do telão.

## Hora

O app busca o horário de Brasília no NTP.br e não usa o relógio do computador, que pode estar
errado. Sem internet no início, ele usa o relógio do computador e o painel avisa. Depois
de aberto, o contador segue sozinho mesmo se a rede ou o app caírem.

A virada é à meia-noite do horário de Brasília, o mesmo de Teresina (`2027-01-01T00:00:00-03:00`). Para mudar, defina
`VIRADA_ALVO` no `.env`, com o fuso, e reinicie o app.

Imagens em `static/virada/`; código em `contador.py` e `static/contador*`.
