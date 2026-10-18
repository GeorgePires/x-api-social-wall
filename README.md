# X API — moderação para telão

Setup local Windows do código fornecido. Python 3.12 em `.venv`, FastAPI,
Uvicorn, HTTPX e python-dotenv. O ambiente usa o Python do runtime local do
Codex como base; se esse runtime for removido, recrie o ambiente com Python 3.10+.

## Instalar Python 3.12 no Windows (outro computador)

Use Python **3.12 de 64 bits** para seguir a mesma série usada neste projeto.
O Codex não é necessário no outro computador. Instale o Python antes de executar
o setup; é preciso acesso à internet para baixar as dependências.

1. Acesse a [página oficial do Python 3.12.10](https://www.python.org/downloads/release/python-31210/).
2. Na seção **Files**, baixe **Windows installer (64-bit)**, para Windows com processador Intel/AMD de 64 bits. Não escolha o pacote *embeddable*.
3. Abra o instalador, marque **Add python.exe to PATH** e mantenha o launcher **py** habilitado. Clique em **Install Now** e aguarde a conclusão.
4. Feche e abra novamente o PowerShell ou o terminal do VS Code para atualizar o PATH.
5. Confira a versão instalada:

```powershell
py -3.12 --version
```

A saída deve começar com `Python 3.12.`. A versão 3.12.10 é a última da série
com instalador tradicional para Windows; não é a atualização de segurança mais
recente da série. Consulte a página oficial para acompanhar as atualizações.

Depois de clonar ou extrair o projeto, abra o PowerShell na pasta que contém
`setup.ps1` e execute:

```powershell
$python312 = py -3.12 -c "import sys; print(sys.executable)"
if ($LASTEXITCODE -ne 0) { throw 'Instale o Python 3.12 antes de continuar.' }
.\setup.ps1 -PythonExe $python312
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
```

O parâmetro `-PythonExe` seleciona explicitamente o Python instalado, mesmo se
houver outras versões ou o runtime do Codex. O setup cria `.venv`, instala as
versões de `requirements.lock.txt` e copia `.env.example` para `.env` se ele ainda
não existir. Não copie a pasta `.venv` de outro computador: crie o ambiente localmente.

Se `py` não for reconhecido, confira a instalação do launcher ou informe o caminho
completo do Python instalado, por exemplo:

```powershell
.\setup.ps1 -PythonExe "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
```

Se o PowerShell bloquear o script, execute os mesmos passos diretamente, sem
alterar a política de execução do computador:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Execute uma linha por vez e, se houver erro, corrija-o antes de continuar.
Configure o `.env` conforme a seção **Configurar integração real** abaixo: token,
hashtags e modo `live`. O arquivo inicial usa modo `demo`, sem consultas ao X.
Por fim, siga a seção **Executar**. A instalação em uma máquina limpa ainda não
foi validada; este guia descreve o procedimento previsto pelos scripts do projeto.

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
