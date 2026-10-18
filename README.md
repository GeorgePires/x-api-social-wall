# X API — moderação para telão

Setup local Windows do código fornecido. Python 3.12 em `.venv`, FastAPI,
Uvicorn, HTTPX e python-dotenv. O ambiente usa o Python do runtime local do
Codex como base; se esse runtime for removido, recrie o ambiente com Python 3.10+.

## Executar

No PowerShell, nesta pasta:

```powershell
.\run.ps1
```

Se a política de execução bloquear o script, use diretamente:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1
```

Abra http://127.0.0.1:8000/ para o painel e http://127.0.0.1:8000/telao para a projeção.
O Swagger continua em `/docs`. O modo `demo` inicia vazio e não consulta o X.
Os posts fictícios foram removidos da aplicação; existem somente nos testes automatizados.
Encerre com Ctrl+C. O script executa somente um processo, pois o estado fica em memória.

## Configurar integração real

Edite `.env` localmente (não publique nem envie o token em conversas):

```dotenv
APP_MODE=live
X_BEARER_TOKEN=seu_token
WEBHOOK_TELAO=
X_QUERY="#suafesta -is:retweet -is:reply"
POLL_INTERVAL_SECONDS=30
```

Reinicie a API após alterações. São necessários acesso ao endpoint de busca
recente no X e o Bearer Token. O webhook é opcional: deixe vazio para usar a projeção local.
A disponibilidade, os limites e os custos dependem da conta do X. Trinta segundos é o intervalo
entre ciclos concluídos, não uma garantia de latência de exibição.

## Fluxo e overview do plano

1. **Coleta:** consulta a busca recente pela hashtag, excluindo reposts e respostas.
   Percorre as páginas e usa `since_id` para buscar posts novos nos ciclos seguintes.
2. **Moderação:** `GET /pendentes` lista os posts; um operador aprova usando
   `POST /aprovar/{post_id}` ou o botão no painel. Os cards mostram autor, foto quando
   disponível, mensagem, hashtags, data e os dados JSON recebidos. A documentação `/docs`
   continua disponível para testes manuais.

   Fotos anexadas aparecem nos cards e na projeção, mantendo a ordem dos anexos.
   Clique em uma foto para abrir o arquivo original. Vídeos e GIFs têm somente prévia
   estática quando fornecida pelo X; reprodução não está implementada. As imagens são
   carregadas diretamente do CDN do X, sem download permanente e sem expor o token.
3. **Exibição:** a aprovação coloca o post em `/telao`, que alterna os aprovados a cada
   10 segundos e oferece tela cheia. Se configurado, o webhook também recebe o post.
4. **Operação:** `GET /health` informa modo e última falha da coleta;
   `GET /aprovados` lista os posts enviados nesta execução.

O painel e a projeção atualizam os dados locais a cada 2 segundos, sem fazer consultas
extras ao X. A coleta no X roda no servidor mesmo com o navegador fechado, enquanto a
aplicação estiver ligada. Selecione um intervalo de 20 a 300 segundos no painel
(válido até reiniciar), ou configure o padrão no `.env`. A nova escolha vale nos próximos
ciclos, respeitando a espera atual. O botão de consulta manual antecipa uma coleta,
mas respeita a espera de recuperação após erros. Uma busca com zero resultados é sucesso;
o painel diferencia isso de falha e informa o horário da última consulta bem-sucedida.

Após cada busca bem-sucedida, a aplicação verifica pendentes e aprovados por ID em
`GET /2/tweets`, em lotes de até 100. Posts explicitamente informados pelo X como
inexistentes ou inacessíveis saem das duas filas e da projeção local. Ausência na busca,
falha de rede, autenticação, limite de uso ou resposta ambígua não é tratada como exclusão.
Isso depende de o X já refletir a alteração; não há garantia de remoção instantânea.
Envios passados a um webhook externo não são desfeitos. A verificação acrescenta
consultas e consumo de leitura a cada ciclo, proporcional aos posts retidos.

Para integração futura com software de projeção, `/aprovados` entrega JSON com os posts
enriquecidos e `/telao` oferece uma página visual. Integrações nativas com TouchDesigner
ou Resolume (incluindo captura/Spout/NDI) não foram implementadas nem verificadas.

## Ajustes em relação ao trecho original

- Inicialização e encerramento pelo `lifespan` do FastAPI.
- Configuração por `.env` e validação das opções obrigatórias no modo real.
- Timeout, verificação de HTTP, novas tentativas e espera após limite de requisições.
- Paginação e deduplicação; o cursor avança após o ciclo completo.
- Sem webhook, aprovação é local. Com webhook, o post só sai dos pendentes após sucesso HTTP; falha retorna 502.
- Aprovações simultâneas são serializadas neste processo.
- Cabeçalho `Idempotency-Key` com o ID do post: o receptor precisa implementá-lo
  para evitar duplicação quando recebe o post mas a confirmação se perde.

## Antes de usar em um evento

O protótipo mantém filas e cursor em memória: reiniciar perde os dados, e a
primeira busca pode incluir posts anteriores ao evento. Defina a janela de coleta.
O serviço escuta apenas em `127.0.0.1`, sem autenticação. Para operação em rede,
adicione autenticação da moderação, HTTPS e controle de acesso.

Próximas etapas: persistência em SQLite/PostgreSQL, rejeição/retirada de posts,
integração com software de projeção, contrato/autenticação do webhook, controle de retenção
e teste com o volume e a conta reais. Não use múltiplos workers com as listas atuais.
O guia detalhado ainda não foi recebido; este overview se baseia no código enviado.

## Reinstalar e verificar

```powershell
.\setup.ps1
# Em outro computador, se necessário:
.\setup.ps1 -PythonExe 'C:\caminho\python.exe'
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m pip check
```

`requirements.lock.txt` registra as versões instaladas. `setup.ps1` preserva o `.env`
existente. `.env` e `.venv` são ignorados pelo Git.

Referências oficiais:
- https://fastapi.tiangolo.com/advanced/events/
- https://docs.x.com/x-api/posts/search-recent-posts
- https://docs.x.com/x-api/fundamentals/rate-limits
