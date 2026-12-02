# Klara Bot — Triagem de mensagens e agenda com IA

Projeto do **Desafio Técnico KODIE — IA e Automação**.

A Klara é uma Amiga Artificial que lê mensagens de uma comunidade do Discord, usa IA para entender o que cada uma pede e deixa uma automação no n8n decidir o que fazer: responder, chamar a moderação, apagar spam ou anotar um compromisso no Google Calendar.

---

## 1. Apresentação da ideia

Klara é o nome do meu bot de Discord, uma homenagem à personagem de *Klara and the Sun*. Ele já tinha comandos de música e de IA, e eu quis dar a ele uma função útil de verdade: ajudar a organizar o atendimento de uma comunidade, mantendo a personalidade atenciosa e um pouco ingênua da personagem.

Durante o desenvolvimento, acrescentei um extra: pedir para a Klara anotar compromissos no Google Calendar por mensagem, como "marca reunião do grupo na sexta às 14h".

## 2. Problema escolhido

O projeto combina dois dos casos propostos no desafio e acrescenta um extra:

- **4.1 Classificação de mensagens:** uma comunidade recebe dúvidas, denúncias, spam e conversa solta, e uma pessoa precisa ler tudo e encaminhar manualmente. A IA classifica cada mensagem e a automação encaminha.
- **4.4 Assistente de perguntas frequentes:** as dúvidas recebem uma resposta gerada pela IA, no tom da personagem.
- **Extra, agenda:** a IA também interpreta pedidos de compromisso (título, data e hora) e o n8n cria o evento no Google Calendar.

## 3. Solução proposta

Cada mensagem passa por três etapas:

1. A **API** (FastAPI) recebe a mensagem e a envia para a **IA** (Gemini) com um prompt estruturado.
2. A IA devolve um **JSON** com categoria, gravidade, ação, resumo, a resposta da Klara e, quando for o caso, os dados do evento. A API valida esse JSON e corrige a ação com base na categoria.
3. O **n8n** lê o resultado e escolhe o caminho.

```mermaid
flowchart LR
    A[Mensagem] --> B[Webhook]
    B --> C[Normalizar dados]
    C --> D[API /analisar]
    D --> E{Rotear por categoria}
    E -->|denuncia| F[Alerta no Discord]
    E -->|spam| G[Registrar spam]
    E -->|agenda| H[Google Calendar]
    E -->|duvida / off_topic| I[Responder ao bot]
    F --> I
    G --> I
    H -->|sucesso| J[Responder agenda ok]
    H -->|erro| K[Responder agenda erro]
```

| Categoria | Ação | O que acontece |
|---|---|---|
| `duvida` | `responder` | A Klara responde no canal, no tom da personagem |
| `off_topic` | `responder` | A Klara responde com uma frase curta e simpática |
| `denuncia` | `alertar_moderacao` | Um alerta vai para o canal da moderação no Discord |
| `spam` | `apagar` | A mensagem é marcada para exclusão, sem resposta pública |
| `agenda` | `criar_evento` | O evento é criado no Google Calendar (só para a pessoa autorizada) |

A IA participa **interpretando** o texto, **classificando** e **escrevendo** a resposta. A automação cuida do **encaminhamento**.

## 4. Tecnologias utilizadas

- **Python** e **FastAPI** (API)
- **Pydantic** (validação do JSON)
- **Gemini API** (modelo de IA, chamada pela API REST com `httpx`)
- **n8n** (automação), executado localmente com Node.js
- **Google Calendar** (node do n8n com OAuth2)
- **discord.py** (cog de exemplo do bot)
- **pytest** (testes da API)
- **Docker** e **Docker Compose** (arquivos opcionais, veja a seção 6.8)

## 5. Funcionamento do sistema

### 5.1 API (`app/`)

| Arquivo | Função |
|---|---|
| `main.py` | Rotas `GET /saude` e `POST /analisar`, e as regras de validação |
| `ia.py` | Chamada ao Gemini, com saída em JSON |
| `prompt.py` | Prompt do sistema: personalidade da Klara, categorias, regras e exemplos |
| `schemas.py` | Modelos Pydantic e a regra categoria → ação |
| `tempo.py` | Data e hora atuais no fuso configurado (a IA precisa saber o que é "amanhã") |

**Requisição**

```json
{
  "mensagem": "Que horas começa o evento de sábado?",
  "autor": "Lari",
  "pode_agendar": false
}
```

O campo `pode_agendar` é opcional e vale `false` por padrão. Veja a seção 8.

**Resposta**

```json
{
  "categoria": "duvida",
  "gravidade": "baixa",
  "acao": "responder",
  "resumo": "Pergunta o horário do evento de sábado.",
  "resposta_klara": "Boa pergunta! Vou pedir para alguém da equipe confirmar o horário para você.",
  "evento": null
}
```

**Resposta para um pedido de agenda** (com `pode_agendar: true`)

```json
{
  "categoria": "agenda",
  "gravidade": "baixa",
  "acao": "criar_evento",
  "resumo": "Pede para marcar a reunião do grupo na sexta às 14h.",
  "resposta_klara": "Anotado! Reunião do grupo na sexta-feira, às 14h.",
  "evento": {
    "titulo": "Reunião do grupo",
    "inicio": "2026-12-04T14:00:00-03:00",
    "fim": "2026-12-04T15:00:00-03:00",
    "descricao": ""
  }
}
```

**Validações feitas pela API**

- A mensagem não pode ser vazia e tem limite de tamanho (erro 422).
- Se a IA devolver um JSON fora do formato, a API responde 502 em vez de repassar dados inválidos.
- A ação é sempre derivada da categoria, mesmo que a IA erre.
- Spam nunca recebe resposta pública.
- Sem `pode_agendar: true`, o pedido de agenda é recusado e nenhum evento é criado.
- Se faltar data ou hora, a Klara pergunta em vez de inventar.
- Horários que já passaram são recusados.
- Se a IA não informar o término, o evento dura 1 hora.
- O campo `evento` é descartado em qualquer categoria que não seja `agenda`.

### 5.2 Prompt

O prompt (`app/prompt.py`) define a personalidade da Klara, as categorias, a gravidade, as ações, o formato exato do JSON e exemplos de cada caso. A API também envia a data e a hora atuais a cada chamada, para a IA converter expressões como "amanhã" e "sexta" em datas reais. O prompt trata a mensagem do usuário como dado, e não como instrução, para reduzir tentativas de prompt injection.

### 5.3 Fluxo no n8n (`n8n/klara_triagem_workflow.json`)

| Node | Tipo | Função |
|---|---|---|
| **Webhook** | Webhook | Recebe `POST /klara-triagem` com `mensagem`, `autor` e `pode_agendar` |
| **Normalizar dados** | Edit Fields | Extrai e padroniza os campos |
| **Chamar API Klara** | HTTP Request | Envia a mensagem para `POST /analisar` |
| **Rotear por categoria** | Switch | Separa `denuncia`, `spam`, `agenda` e o restante |
| **Alertar moderação (Discord)** | HTTP Request | Envia o alerta ao webhook do canal de moderação |
| **Registrar spam** | Edit Fields | Registra a marcação do spam |
| **Criar evento (Google Calendar)** | Google Calendar | Cria o evento com título, início e fim vindos da IA |
| **Responder ao bot** | Respond to Webhook | Devolve o JSON da análise |
| **Responder agenda (ok)** | Respond to Webhook | Devolve a análise com o link do evento criado |
| **Responder agenda (erro)** | Respond to Webhook | Se o Calendar falhar, devolve uma mensagem de erro educada |

### 5.4 Bot (`bot/triagem.py`)

Um cog de exemplo, em discord.py 2.x, que mostra como ligar o bot ao fluxo: ele envia as mensagens ao webhook do n8n e executa a ação devolvida. Só o usuário do `DONO_DISCORD_ID` é marcado como autorizado a agendar.

> Os testes do desafio foram feitos enviando requisições direto ao webhook do n8n. O cog é um exemplo de integração e não foi usado nos testes.

## 6. Como executar

### 6.1 Pré-requisitos

- **Python** 3.12 ou superior (testado com 3.14)
- **Node.js** entre 20.19 e 24.x, para rodar o n8n
- Uma chave da API do Gemini, criada no [Google AI Studio](https://aistudio.google.com/apikey)
- (Opcional) Uma conta Google, para o Google Calendar
- (Opcional) Um webhook de canal do Discord, para o alerta de denúncias

### 6.2 Configuração

```bash
git clone https://github.com/L4r1-aaa/klara-bot.git
cd klara-bot
python -m venv .venv
```

Ative o ambiente virtual e instale as dependências:

```powershell
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

```bash
# Linux / macOS
source .venv/bin/activate
pip install -r requirements.txt
```

Crie o arquivo `.env` a partir do exemplo e preencha os valores:

```powershell
copy .env.example .env      # Linux/macOS: cp .env.example .env
```

| Variável | Para que serve |
|---|---|
| `GEMINI_API_KEY` | Chave da API do Gemini (obrigatória) |
| `GEMINI_MODEL` | Modelo do Gemini (padrão `gemini-3.6-flash`; confira no AI Studio qual está disponível para você) |
| `TIMEZONE` | Fuso para interpretar "hoje", "amanhã" etc. (padrão `America/Sao_Paulo`) |
| `DISCORD_MOD_WEBHOOK_URL` | Webhook do canal de moderação (opcional; sem ele só o alerta falha) |
| `N8N_WEBHOOK_URL`, `TRIAGEM_CANAL_ID`, `DONO_DISCORD_ID` | Usadas só pelo cog do bot |

> Nunca publique o `.env`. Ele está no `.gitignore`.

### 6.3 Rodar a API (terminal 1)

```bash
uvicorn app.main:app --reload --reload-dir app
```

Teste em http://127.0.0.1:8000/saude (deve mostrar `{"status":"ok"}`). A documentação interativa fica em http://127.0.0.1:8000/docs, onde dá para testar o `POST /analisar` direto pelo navegador.

### 6.4 Rodar o n8n (terminal 2)

Defina as variáveis e inicie o n8n. No PowerShell:

```powershell
$env:N8N_EDITOR_BASE_URL="http://localhost:5678"
$env:WEBHOOK_URL="http://localhost:5678/"
$env:N8N_BLOCK_ENV_ACCESS_IN_NODE="false"
$env:GENERIC_TIMEZONE="America/Sao_Paulo"
$env:TZ="America/Sao_Paulo"
# opcional, para o alerta de denúncias:
# $env:DISCORD_MOD_WEBHOOK_URL="URL-do-webhook-do-discord"
npx n8n
```

No Linux/macOS, use `export NOME="valor"` no lugar de `$env:NOME="valor"`.

Abra **http://localhost:5678** (só isso, sem nada depois) e crie a conta local.

- `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` permite que o node do Discord leia a variável `DISCORD_MOD_WEBHOOK_URL`.
- `WEBHOOK_URL` e `N8N_EDITOR_BASE_URL` garantem que a URL de retorno do login do Google seja a correta.

### 6.5 Importar o fluxo

1. No n8n, crie um workflow novo.
2. No menu **⋯** do topo, escolha **Import from file** e selecione `n8n/klara_triagem_workflow.json`.
3. Confira o node **Chamar API Klara**. O arquivo usa `http://127.0.0.1:8000/analisar`, que é o endereço da API rodando na sua máquina.

### 6.6 Conectar o Google Calendar (opcional)

Sem essa etapa, as categorias de dúvida, denúncia e spam funcionam normalmente. Só o caminho de agenda precisa dela.

1. No [Google Cloud Console](https://console.cloud.google.com), crie um projeto e ative a **Google Calendar API**. (A conta precisa ter a verificação em duas etapas ligada.)
2. Em **Google Auth Platform**, configure o app com público **Externo** e adicione o seu e-mail em **Usuários de teste**.
3. Em **Clientes**, crie um cliente do tipo **Aplicativo da Web**. Em **URIs de redirecionamento autorizados**, cadastre exatamente:
   ```
   http://localhost:5678/rest/oauth2-credential/callback
   ```
4. No n8n, abra o node **Criar evento (Google Calendar)**, crie a credencial **Google Calendar OAuth2 API**, cole o Client ID e o Client Secret e clique em **Sign in with Google**. O Google avisa que o app não foi verificado: use **Avançado > Acessar (não seguro)**, porque o app é seu.
5. No campo **Calendar** do node, escolha a sua agenda na lista (**From list**).

### 6.7 Testar

No n8n, clique em **Execute** (ou **Execute workflow**) no canvas, para ele ficar esperando uma requisição, e envie:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:5678/webhook-test/klara-triagem -ContentType "application/json" -Body '{"mensagem": "o fulano me xingou no privado", "autor": "Lari"}'
```

A URL `webhook-test` vale para **uma execução** por clique em **Execute**. Os nodes ficam verdes no canvas e o JSON volta na resposta.

| Mensagem | Resultado esperado |
|---|---|
| `Que horas começa o evento de sábado?` | `duvida`, `responder` |
| `o fulano me xingou no privado` | `denuncia`, `alertar_moderacao` |
| `COMPRE SEGUIDORES AGORA http://link-estranho.xyz` | `spam`, `apagar`, resposta vazia |
| `marca reunião do grupo na sexta às 14h` (com `"pode_agendar": true`) | `agenda`, `criar_evento`, evento no Google Calendar |

Para usar a URL de produção (`/webhook/klara-triagem`), publique o workflow no botão **Publish**.

### 6.8 Testes automatizados

```bash
python -m pytest
```

São 10 testes da API, com a IA simulada (não gastam chamadas ao Gemini): classificação, correção da ação pela categoria, JSON inválido da IA, mensagem vazia e as regras de agenda (permissão, falta de horário, horário no passado, evento ignorado fora da agenda).

### 6.9 Docker (opcional, não validado)

O repositório traz um `Dockerfile` e um `docker-compose.yml` que sobem a API e o n8n em containers:

```bash
docker compose up --build
```

> **Atenção:** esses arquivos **não foram testados**. Toda a validação do projeto foi feita executando a API e o n8n localmente, sem Docker. Se for usá-los, no node **Chamar API Klara** troque a URL para `http://api:8000/analisar`, porque dentro do Docker a API é acessada pelo nome do serviço.

### 6.10 Problemas comuns

| Sintoma | Causa provável e solução |
|---|---|
| `502` com `404 Not Found` do Gemini | O modelo não existe para a sua chave. Ajuste `GEMINI_MODEL` e reinicie a API |
| `502` com `ReadTimeout` | O modelo demorou. O timeout é de 90 segundos; tente um modelo mais leve (por exemplo `-flash-lite`) |
| `Method Not Allowed` no navegador | O `/analisar` só aceita POST. Use o `/docs` ou o PowerShell |
| `The service refused the connection` no node **Chamar API Klara** | A API não está rodando, ou o endereço está errado. Teste `/saude` |
| `Not a valid Google Calendar ID` | Escolha a agenda em **From list** no node do Calendar |
| `Unable to sign without access token` | O login do Google não terminou. Reconecte a credencial |
| `access_denied` no login do Google | O seu e-mail não está em **Usuários de teste** |
| `redirect_uri_mismatch` ou 404 no retorno do login | A URL de redirecionamento no Google precisa ser igual à da credencial do n8n |
| `port 5678 is already in use` | Há outro n8n rodando. Encerre o processo que usa a porta |

## 7. Documentação visual do fluxo

Os prints ficam em `docs/prints/`.

### 7.1 Fluxo completo

Todos os nodes conectados, mostrando a estrutura geral da automação: do webhook de entrada até as três formas de resposta.

![Fluxo completo](docs/prints/01-fluxo-completo.png)

### 7.2 Execução bem-sucedida

Uma execução concluída sem erros, na aba **Executions**.

![Execução bem-sucedida](docs/prints/02-execucao-sucesso.png)

### 7.3 Configuração dos nodes

**Webhook** — recebe um `POST` no caminho `klara-triagem`. A resposta é controlada por um node **Respond to Webhook**, para devolver o JSON da análise a quem chamou.

![Webhook](docs/prints/03-node-webhook.png)

**Normalizar dados (Edit Fields)** — extrai `mensagem`, `autor` e `pode_agendar` do corpo da requisição e padroniza os tipos.

![Normalizar dados](docs/prints/04-node-normalizar.png)

**Chamar API Klara (HTTP Request)** — envia os campos em JSON para `POST /analisar`. É aqui que a IA é consultada, via API.

![Chamar API Klara](docs/prints/05-node-http-api.png)

**Rotear por categoria (Switch)** — lê a categoria devolvida pela API e escolhe o caminho: denúncia, spam, agenda (apenas quando a ação é `criar_evento`) ou o restante.

![Rotear por categoria](docs/prints/06-node-switch.png)

**Alertar moderação (HTTP Request)** — envia a denúncia, com autor, mensagem e resumo, ao webhook do canal de moderação no Discord. A URL vem de uma variável de ambiente, não do fluxo.

![Alertar moderação](docs/prints/07-node-discord.png)

**Registrar spam (Edit Fields)** — registra que a mensagem de spam foi marcada para exclusão.

![Registrar spam](docs/prints/08-node-spam.png)

**Responder ao bot (Respond to Webhook)** — devolve ao chamador o JSON da análise.

![Responder ao bot](docs/prints/09-node-responder.png)

**Criar evento (Google Calendar)** — cria o evento com título, início, fim e descrição vindos da IA. Se falhar, o fluxo segue pela saída de erro e a Klara avisa em vez de dizer que anotou.

![Criar evento no Google Calendar](docs/prints/15-node-calendar.png)

### 7.4 Resultados

| Etapa | Descrição | Print |
|---|---|---|
| Entrada | Dados recebidos pelo Webhook | ![Entrada](docs/prints/10-resultado-webhook.png) |
| Resposta da IA | JSON com categoria, gravidade, ação e resposta | ![JSON da IA](docs/prints/11-resultado-api.png) |
| Dúvida | A Klara responde no tom da personagem | ![Dúvida](docs/prints/12-resultado-duvida.png) |
| Denúncia | Caminho da denúncia e alerta ao Discord | ![Denúncia](docs/prints/13-resultado-denuncia.png) |
| Spam | Ação `apagar`, sem resposta pública | ![Spam](docs/prints/14-resultado-spam.png) |
| Agenda | Caminho da agenda, com o `link_evento` | ![Agenda](docs/prints/16-resultado-agenda.png) |
| Evento criado | O evento aparecendo no Google Calendar | ![Evento no Calendar](docs/prints/17-evento-no-calendar.png) |

## 8. Segurança

- **Credenciais fora do repositório.** A chave do Gemini e as URLs ficam no `.env`, que não é versionado. O repositório traz só o `.env.example`, sem valores.
- **Agenda protegida.** Qualquer pessoa pode mandar mensagem ao bot, mas só quem o bot reconhece como dono da agenda (`DONO_DISCORD_ID`) marca `pode_agendar: true`. Para as demais, a API recusa o pedido com educação.
- **Acesso mínimo ao Google.** O projeto só usa o Google Calendar. Ele não lê nem envia e-mails.
- **Prompt injection.** O prompt trata a mensagem como dado, e a API revalida a saída da IA (formato, categoria, ação e horários), então uma resposta inesperada não vira uma ação.
- **O webhook do n8n é local.** Ele confia em quem o chama. Se for exposto na internet, adicione autenticação.

## 9. Limitações e próximos passos

- O Docker Compose não foi validado (seção 6.9).
- O cog do bot é um exemplo e não foi testado de ponta a ponta com o Discord.
- O alerta de denúncia depende de um webhook de canal do Discord configurado.
- O registro de spam é só uma marcação no fluxo, sem planilha ou banco.
- O app do Google fica em modo de teste, então o login pode precisar ser refeito de tempos em tempos.
- Ideia futura: permitir que a Klara consulte os e-mails novos (somente leitura) quando for perguntada.

## Estrutura do repositório

```
klara-bot/
├── app/                      # API FastAPI (IA, validação, agenda)
│   ├── main.py
│   ├── ia.py
│   ├── prompt.py
│   ├── schemas.py
│   └── tempo.py
├── bot/triagem.py            # cog de exemplo para o bot do Discord
├── n8n/                      # fluxo exportado do n8n
│   └── klara_triagem_workflow.json
├── docs/prints/              # prints do fluxo
├── tests/test_api.py         # testes da API
├── Dockerfile                # opcional, não validado
├── docker-compose.yml        # opcional, não validado
├── pytest.ini
├── requirements.txt
└── .env.example
```