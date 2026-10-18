# Estimativa de consumo — 10/10/2026

O intervalo de 30 segundos corresponde a aproximadamente 120 ciclos por hora.
A implementação espera o intervalo depois de concluir as chamadas; tempo de resposta,
paginação e espera por erros reduzem essa frequência. Consultas manuais podem aumentá-la.

Cada ciclo faz uma busca recente (mais páginas, se necessário) e consulta os IDs de
todos os posts pendentes e aprovados em lotes de até 100 para verificar exclusões.

| Posts retidos durante todo o período | GETs por ciclo, com uma página de busca | GETs/hora | GETs em 6 horas | GETs em 24 horas |
| --- | ---: | ---: | ---: | ---: |
| 0 | 1 | 120 | 720 | 2.880 |
| 1 a 100 | 2 | 240 | 1.440 | 5.760 |
| 101 a 200 | 3 | 360 | 2.160 | 8.640 |
| 901 a 1.000 | 11 | 1.320 | 7.920 | 31.680 |

Com intervalo de 20 segundos, multiplique por 1,5. Com 60 segundos, divida por 2.
São estimativas de chamadas, não de cobrança. A quantidade retida cresce durante o evento.

## Cobrança

A [tabela oficial do X](https://docs.x.com/x-api/getting-started/pricing) informa
US$ 0,005 por post lido e US$ 0,010 por usuário lido. A cobrança de leitura considera
recursos retornados. A documentação prevê deduplicação por dia UTC: recursos repetidos
normalmente não são cobrados novamente nesse dia, mas essa deduplicação não é garantida
em todas as situações. A janela reinicia às 21h de Brasília (meia-noite UTC).

Para orçamento, supondo que os autores expandidos sejam contabilizados como leituras
de usuários, use: posts únicos × US$ 0,005 + autores únicos × US$ 0,010 por janela diária.
Confira a contabilização real das expansões e as tarifas da sua conta no console.

| Recursos no mesmo dia UTC | Estimativa condicional |
| --- | ---: |
| 100 posts + 50 autores | US$ 1,00 |
| 1.000 posts + 300 autores | US$ 8,00 |
| 5.000 posts + 1.000 autores | US$ 35,00 |

Os exemplos não incluem impostos, câmbio, outros usos da conta nem eventual falha de
deduplicação. Um evento que atravesse as 21h pode voltar a contabilizar posts retidos
na janela seguinte. Busca vazia não retorna posts para cobrança de leitura, mas ainda
consome uma requisição dos limites técnicos. As chamadas locais do painel não vão ao X.

## Operação

- Manter 30 segundos inicialmente e acompanhar o consumo real no console do X.
- Encerrar a aplicação depois dos testes/evento: fechar a aba não interrompe a coleta.
- Para volume elevado, definir retenção e frequência separada de verificação de exclusões.
  Essas otimizações ainda não estão implementadas; hoje a verificação ocorre em cada ciclo.
- Configurar um limite de gastos no console do X. Nenhuma configuração de cobrança foi alterada.

O novo comportamento de exclusões foi validado com respostas simuladas. Para ativá-lo,
reinicie o servidor no VS Code. A remoção ocorre após confirmação do X e atualização
local da tela; não há promessa de remoção imediata no instante em que o usuário apaga o post.
