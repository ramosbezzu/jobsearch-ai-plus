<p align="center">
  <img src="assets/mascot/pip_flight_loop.gif" alt="Pip, o pássaro mensageiro" width="200">
</p>

# JobSearch AI Plus

*[Read in English: README.md](README.md)*

Uma busca de emprego que roda na sua máquina, estendida com um **batalhão de candidaturas em paralelo**, uma **rotina diária** (varredura do Gmail, vagas novas, email diário), um **batalhão de estágios**, **gates de elegibilidade** e **ajustes de ranking**. Tudo é guiado pelo seu perfil e por um único arquivo de configuração.

O projeto é construído sobre o [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search) (MIT) e mantém todos os comandos dele (`/setup`, `/scrape`, `/rank`, `/apply`, `/interview`, `/outcome`, ...). A camada "plus" nasceu para o Brasil (prompts em português, portais e ATS brasileiros como Gupy, InHire e Sólides, conta de CLT e PJ), mas todo valor pessoal fica na configuração, então ela serve para qualquer candidato. O [README do upstream](https://github.com/MadsLorentzen/ai-job-search#readme) explica os comandos do núcleo em detalhe.

> Este é um projeto open source independente, sem vínculo, apoio ou manutenção da Anthropic. Ele roda no [Claude Code](https://claude.com/claude-code).

**Índice:** [Caso real](#funciona-um-caso-real) · [O que você ganha](#o-que-você-ganha) · [Requisitos](#requisitos) · [Começo rápido](#começo-rápido) · [1. Configurar MCP](#1-configurar-mcp) · [2. Configurar contas](#2-configurar-contas) · [3. Configurar o perfil](#3-configurar-o-perfil) · [4. Configurar o ranking](#4-configurar-o-ranking) · [Uso diário](#uso-diário) · [Segurança e privacidade](#segurança-e-privacidade) · [Problemas comuns](#problemas-comuns) · [Glossário](#glossário) · [Mapa do repo](#mapa-do-repo) · [Créditos](#créditos-e-licença)

## Funciona: um caso real

Este repo saiu de uma busca de emprego de verdade, rodada com ele mesmo, e terminou em **proposta de emprego**. Números do tracker do autor (julho a dezembro de 2026; quase todos os envios em outubro e novembro, depois que o batalhão entrou), calculados com `scripts/funil.py`:

| Etapa do funil | Resultado |
|---|---|
| Candidaturas enviadas | **273** |
| Com algum retorno (teste, entrevista, contato ou rejeição) | **77 (28%)** |
| Convites para a próxima etapa (teste, vídeo ou entrevista) | **35 (13%)** |
| Proposta | **1: Analista de Sustentação N2** |

Como saiu a proposta: o agente `batalhao-suporte-ptbr` achou a vaga numa página de carreiras na Gupy três dias depois de publicada, deu score 86, passou nos gates, anexou o CV campeão de suporte, pesquisou a pretensão salarial, preencheu o formulário e parou só nas perguntas que exigiam resposta humana. O candidato confirmou e enviou. O `/diario` pegou o convite para o bate-papo com o RH no Gmail e o alarme de convites manteve ele no topo da lista. Do envio à proposta: **11 dias**.

O que aprendemos com o funil: a busca nunca foi o gargalo, o fim do funil é que era. 6 convites se perderam por falta de resposta a tempo, e é por isso que o `/diario` abre com os convites pendentes antes de qualquer candidatura nova. Seu resultado depende do seu perfil e do seu mercado, mas o volume com qualidade e o acompanhamento diário são o que este repo automatiza.

## O que você ganha

| Camada | Comandos e agentes | O que faz |
|---|---|---|
| Núcleo (upstream) | `/setup` `/scrape` `/rank` `/apply` `/interview` `/outcome` `/gmail-sync` `/html-report` `/notion-sync` `/expand` `/upskill` `/add-portal` `/add-template` `/reset` | Perfil, busca, triagem, CV e carta sob medida (LaTeX), preparo de entrevista, tracker |
| Plus: batalhão | `/apply-x4`, agentes `batalhao-dev-ptbr`, `batalhao-dev-en`, `batalhao-suporte-ptbr`, `batalhao-support-en` | Um agente por setor, em paralelo. Cada um escolhe vagas acima do seu ranking mínimo, roda os gates, anexa o seu CV campeão, escreve carta só quando o formulário exige, pesquisa a pretensão salarial, preenche o formulário e envia. Para em CAPTCHA, senha, código, teste ou vídeo e deixa a vaga na fila para você. |
| Plus: rotina diária | `/diario` | Varre o Gmail atrás de retornos e atualiza o tracker, marca as threads, busca vagas novas, manda **um email diário para você mesmo** com os links e mostra um status com convites abertos, candidaturas paradas e follow-ups. |
| Plus: estágios | `/intern-apply` | A mesma ideia do batalhão para estágios, guiada pelos cursos do seu perfil. |
| Plus: agentes extras | `linkedin-c1`, `batalhao-freela` | Busca no LinkedIn de vagas que pedem um idioma que você domina (`language_search`; o nome é histórico), só lista e nunca se candidata; caçador de freelas e contratos e ajudante dos agentes de setor. |
| Plus: regras | gates A a E, ajustes de ranking | Vetos duros (formação, experiência comprovada, senioridade, CNH, local, idioma) e ajustes de score (nível, moeda do contrato, proximidade, frescor, concorrência), tudo em `config/plus.json`. |
| Plus: scripts | `scripts/*.py` | Reservas e deduplicação entre agentes, ritmo por domínio e lista de bloqueio, funil e follow-up, monitor de páginas de carreira, alarme de convites, conversão CLT para PJ, uma pasta por candidatura. |

```
 /setup        /scrape + /diario vagas            /apply-x4  (ou /apply para uma vaga)
   |                    |                              |
 perfil  ->    seen_jobs.json  ->  /rank  ->   gates A..E + ajustes = score final
 + config            |                              |
                     v                              v
              email diário para você       agentes de setor em paralelo (claim, pace, pacote,
              (links, status)              formulário, envio ou fila para um humano)
                     ^                              |
                     +------ /diario: Gmail, marcadores, tracker, convites <-------+
```

## Requisitos

- [Claude Code](https://claude.com/claude-code) (não tem plano gratuito: assinatura Claude Pro/Max/Team ou créditos de API).
- Python 3.10+ (os scripts usam só a biblioteca padrão) e [Bun](https://bun.sh) (CLIs dos portais).
- LaTeX com `lualatex` (CV) e `xelatex` (carta). Só para o `/apply` a checagem de ATS é opcional (`pip install pypdf` ou Poppler `pdftotext`); o batalhão **exige** o Poppler (`pdftotext` e `pdfinfo`: `apt install poppler-utils` ou `brew install poppler`).
- Para o batalhão: **Linux, macOS ou WSL2** (os scripts usam `fcntl`; Windows nativo não é suportado), Node.js (`npx`), o Playwright CLI e um Chromium do Playwright. O `rsync` copia perfis de navegador quando existe (senão há cópia simples).
- Uma conta Gmail conectada ao Claude Code por MCP, para `/diario`, `/intern-apply` e `linkedin-c1` (o batalhão em si não precisa de Gmail).

## Começo rápido

### 1. Fork e clone

```bash
gh repo fork ramosbezzu/jobsearch-ai-plus --clone
cd jobsearch-ai-plus
gh repo set-default <seu-usuario-github>/jobsearch-ai-plus
```

> [!IMPORTANT]
> **Um fork deste repo é sempre público**, e o `/setup` grava seus dados pessoais (nome, contatos, histórico profissional, pretensão salarial) em arquivos **versionados**. Se esta cópia é para a sua busca de emprego e não para contribuir de volta, use um **repositório privado** com este repo como `upstream`: a receita de dois minutos está na [seção 8 do SETUP.md](SETUP.md#8-pulling-upstream-updates-into-your-fork). A camada plus mantém os próprios dados de execução (config, CVs, tracker, rodadas, perfis de navegador) fora do git, mas o `CLAUDE.md` e os arquivos de skill que o `/setup` preenche são versionados.

### 2. Instale as ferramentas

```bash
# CLIs dos portais (Bun)
for tool in linkedin-search freehire-search; do (cd .agents/skills/$tool/cli && bun install); done

# automação de navegador do batalhão (Playwright CLI + Chromium)
npx @playwright/cli --help          # coloca a CLI no cache em ~/.npm/_npx
npx playwright install chromium     # Chromium em ~/.cache/ms-playwright

# checagem de ATS (opcional)
pip install pypdf
```

As skills de portais dinamarqueses que vêm do upstream (`jobbank`, `jobdanmark`, `jobindex`, `jobnet`) ficam em `.agents/skills/`; ignore-as ou adicione portais do seu mercado com `/add-portal`. No macOS defina `PLAYWRIGHT_CHROMIUM_EXECUTABLE` com o caminho do seu Chromium (a descoberta automática só conhece o layout de cache do Linux).

### 3. Crie seus arquivos de configuração privados

```bash
cp config/plus.example.json config/plus.json            # candidato, setores, ranking, gates, geografia, portais, gmail
cp config/estagios.example.json config/estagios.json    # só se for usar o /intern-apply
mkdir -p cv/champions documents/applications
```

Os dois arquivos de config estão no `.gitignore`. O que colocar neles está explicado abaixo. No fim, `python3 scripts/plus_config.py check` lista o que ainda falta (dados de exemplo em `candidate`, setor sem CV ou sem arquivo de agente, falta do arquivo de respostas confirmadas).

### 4. Conecte, entre nas contas, configure

1. [Configurar MCP](#1-configurar-mcp) (Gmail primeiro).
2. [Configurar contas](#2-configurar-contas): entre nos portais uma vez no perfil mestre do navegador.
3. [Configurar o perfil](#3-configurar-o-perfil): rode `claude`, depois `/setup`, depois preencha `config/plus.json` e coloque seus CVs campeões.
4. [Configurar o ranking](#4-configurar-o-ranking): gates, limites, ajustes.

### 5. Primeira rodada

```text
/scrape                   # ou: /diario vagas        (busca vagas novas)
/rank                     # pontua o que foi achado
/diario status            # sem Gmail e sem busca: só o status consolidado
/apply-x4 sem-busca r 80  # um pacote por setor da fila ranqueada, score final mínimo 80
```

Comece o `/apply-x4` com um lote pequeno e acompanhe os primeiros envios. Leia [Segurança e privacidade](#segurança-e-privacidade) antes de deixar qualquer coisa ser enviada.

---

## 1. Configurar MCP

O kit usa três tipos de ferramenta. Só o primeiro é um servidor MCP.

| Necessidade | Usado por | Como é fornecido | Obrigatório? |
|---|---|---|---|
| **Gmail** (`mcp__claude_ai_Gmail__*`) | `/diario`, `/intern-apply`, `linkedin-c1`, `/gmail-sync` | conector Gmail do claude.ai | Obrigatório para esses comandos; o batalhão e o `/apply` funcionam sem ele |
| **Notion** | `/notion-sync` | servidor MCP do Notion | Opcional |
| **Navegador** | os agentes de setor | Playwright CLI controlado por `scripts/application-browser.py` (não é MCP) | Obrigatório para envio autônomo |
| Web | todas as etapas de pesquisa | `WebFetch` e `WebSearch` nativos do Claude Code | Nativo |

### Gmail

1. No claude.ai abra **Settings, Connectors, Gmail** e conecte a conta Google que você usa nas candidaturas (OAuth: o repo nunca vê sua senha). Recomendo um endereço dedicado à busca de emprego: o email diário, os marcadores e as confirmações ficam todos nele.
2. Abra o Claude Code logado na **mesma conta do claude.ai**. O conector aparece sozinho. Confira com `/mcp`: o Gmail deve constar como conectado.
3. Teste de fumaça: rode `/diario email`. A fase 1.0 do `/diario` chama `list_labels` como teste de vida e cria os marcadores necessários com `create_label`. Se as ferramentas não existirem, ele registra **"Gmail MCP: FORA"**, pula a fase do Gmail e segue; nunca recorre a IMAP ou a outro canal.
4. Os marcadores são referidos **pelo nome**, nunca por id. Nas skills, `P/<chave>` e `I/<chave>` abreviam `<gmail.label_prefix>/<gmail.labels.<chave>>` e `<gmail.internship_label_prefix>/<gmail.labels.<chave>>`; o `/diario` monta os nomes da config, cria os que faltam e guarda os ids só em memória durante a conversa. Todo nome é configurável: o prefixo (`gmail.label_prefix`, padrão `Candidaturas`; `gmail.internship_label_prefix`, padrão `Estagios`) e cada marcador abaixo dele (`gmail.labels.open`, `closed`, `paused`, `talent_pool`, `quick_jobs`, `action_required`, `invitation_open`, `invitation_lost`, `underqualified`, `stale`, `daily_links`, `internship_links`). A árvore padrão:

   ```
   Candidaturas/Em aberto            Candidaturas/Em aberto/Exige sua acao
   Candidaturas/Encerradas           Candidaturas/Convite aberto
   Candidaturas/Pausadas             Candidaturas/Convite perdido
   Candidaturas/Banco de talentos    Candidaturas/Underqualified
   Candidaturas/Vagas rapidas        Candidaturas/Antigas sem retorno
   Candidaturas/LINKS DE VAGAS PARA SE CANDIDATAR   (o email diário; estágios: Estagios/LINKS DE ESTÁGIOS PARA SE CANDIDATAR)
   ```
5. Filtros opcionais do Gmail: `docs/gmail/*.example.xml`. Revise, troque o prefixo dentro deles se você mudou na config, e importe em Gmail **Configurações, Filtros e endereços bloqueados, Importar filtros**. Eles **adicionam** marcadores, marcam convites com estrela ou como importantes e impedem que esses emails caiam no spam; nunca arquivam nem apagam.
6. Permissões. O Claude Code pergunta antes de cada chamada de ferramenta MCP. Para parar de perguntar nas leituras, coloque-as em `.claude/settings.local.json` (fora do git; o `.claude/settings.json` compartilhado é fixado pelo `tools/security_guards.py`):

   ```json
   {
     "permissions": {
       "allow": [
         "mcp__claude_ai_Gmail__list_labels",
         "mcp__claude_ai_Gmail__search_threads",
         "mcp__claude_ai_Gmail__get_thread",
         "mcp__claude_ai_Gmail__get_message"
       ]
     }
   }
   ```

   Deixe `send_message`, `label_thread`, `create_label` e as demais escritas em "perguntar" até confiar no fluxo. Emails só saem de você para **`candidate.notify_email`** (você mesmo): o resumo diário do `/diario`, o resumo do `/intern-apply`, o resumo do `linkedin-c1` e o lembrete opcional do cron. O `/diario` também usa `mark_thread_spam`, só para golpe ou lixo evidente. As skills nunca respondem, encaminham nem escrevem para terceiros, e nunca anexam arquivos (anexos enviados pelo conector corromperam PDFs nos testes; por isso os rascunhos saem sem anexo e você anexa o CV).
7. Usa outro servidor MCP de Gmail? As skills citam os ids de ferramenta do claude.ai. Troque tudo de uma vez com `grep -rl 'mcp__claude_ai_Gmail__' .claude | xargs sed -i 's/mcp__claude_ai_Gmail__/mcp__<seu-servidor>__/g'` e confira se o seu servidor expõe `search_threads`, `get_thread`, `get_message`, `list_labels`, `create_label`, `label_thread`, `unlabel_thread` e `send_message`.
8. Os links do email diário podem chegar reescritos como redirecionamento do Google (`google.com/url`). O `docs/MODELO-EMAIL.md` documenta o contorno (`<span></span>` vazio dentro dos domínios) usado nos modelos de email.

### Notion (opcional)

```bash
claude mcp add --transport http notion https://mcp.notion.com/mcp
```

Abra uma sessão **nova** (servidores adicionados no meio de uma sessão só entram ao reiniciar), rode `/mcp` para concluir o login OAuth e depois `/notion-sync`. Se o Notion não estiver acessível, o comando imprime uma linha e sai.

### Navegador (não é MCP)

Os agentes de setor controlam um Chromium de verdade pelo Playwright CLI, com um perfil persistente por agente, sempre por `scripts/application-browser.py`. A preparação está em [Configurar contas](#2-configurar-contas).

### Agendamento

`scripts/lembrete_8h.sh` é um lembrete diário pronto para o cron (a linha da crontab está no cabeçalho do arquivo). `DRY=1 scripts/lembrete_8h.sh` é um teste seguro: monta o HTML e só chama `list_labels` para provar que o Gmail responde, com a ferramenta de envio bloqueada. Ele roda o Claude sem interface com as ferramentas nativas limitadas a `Read` e `ToolSearch` (`--tools`) e só `send_message` pré-aprovada, e o prompt fixa o único destinatário (`candidate.notify_email`; o script se recusa a rodar com endereço vazio ou de exemplo). Ele lida com títulos de anúncios, que são texto não confiável: mantenha assim e não amplie as ferramentas dele.

---

## 2. Configurar contas

O repo nunca guarda senha. As contas entram de quatro formas.

| Conta | Para quê | Onde fica |
|---|---|---|
| Claude (Pro/Max/Team ou API) | roda tudo | login do Claude Code |
| GitHub | a sua cópia privada deste repo | `gh auth login` |
| Gmail (o conectado) | confirmações, retornos, email diário, marcadores | conector MCP (acima). Use **este mesmo endereço em todos os formulários**: `candidate.notify_email` na config e a resposta de email em `documents/applications/RESPOSTAS-CONFIRMADAS.md` |
| Portais de vagas (Gupy, LinkedIn, InHire, Sólides, Greenhouse, Lever, Ashby, Workable, ...) | enviar candidaturas | cookies dentro do **perfil mestre do navegador**, `output/private/chromium-profile` |

### Entre uma vez: o perfil mestre do navegador

Os agentes nunca fazem login sozinhos. Você entra **uma vez**, à mão, num navegador que usa o perfil mestre. Cada agente recebe então uma **cópia** própria desse perfil (`output/private/profiles/batalhao-<seg>`), então o mestre nunca é alterado e os agentes nunca dividem sessão.

```bash
npx @playwright/cli --help && npx playwright install chromium    # uma vez (ver Começo rápido)

python3 scripts/application-session.py login --headed   # abre um Chromium visível no perfil mestre (precisa de tela; WSLg serve)
# entre em todos os portais pelos quais vai se candidatar: LinkedIn, Gupy, InHire, Sólides ... resolva CAPTCHA você mesmo
python3 scripts/application-session.py save              # guarda o estado da sessão (cookies, storage) em modo privado
python3 scripts/application-browser.py close              # fecha o navegador e grava o perfil em disco
```

Sem tela (servidor, SSH)? Rode `python3 scripts/application-session.py login` (sem interface) e depois `python3 scripts/batalhao.py painel`: ele imprime uma URL local (`http://localhost:9323`) onde você vê e assume a aba para fazer o login; termine com `application-session.py save`, `application-browser.py close` e `batalhao.py painel fechar`.

Depois disso cada agente só roda `python3 scripts/batalhao.py browser-open <seg>`, que copia o perfil mestre no primeiro uso, e controla o próprio navegador com `python3 scripts/batalhao.py nav <seg> <comando>` (goto, snapshot, fill, click, upload...). Variáveis de ambiente não sobrevivem entre as chamadas do Bash do Claude Code, então os agentes nunca dependem de `export`; é isso que os mantém fora da sessão mestre. `python3 scripts/application-session.py status` mostra se o perfil mestre e um estado salvo existem.

Os agentes também se recusam a digitar dados de contato num formulário enquanto `candidate` no `config/plus.json` ainda tiver os valores de exemplo (Alex Example, email `@example.com` ou `+55 11 90000-0000`): a vaga vai para a fila humana.

Observações:

- A Gupy guarda **um perfil de candidato por conta**. Na prática, os campos do perfil (experiências com datas, habilidades) e os testes objetivos pesam na triagem, não só o PDF; preencha esse perfil para o setor em que você mais se candidata.
- A busca no LinkedIn pela CLI pública não precisa de login. O login no perfil mestre serve só para candidaturas do tipo "Candidatura simplificada", em volume baixo: o batalhão permite poucas buscas de LinkedIn por agente (`portals.linkedin_searches_per_agent`) e dá ritmo a todo domínio.
- Greenhouse, Lever, Ashby, Workable e a maioria das páginas de carreira não pedem conta. Alguns mandam um código por email para o Gmail acima: o agente para e deixa a vaga na fila para você.
- Senhas: se um passo assistido por humano precisar de senha, `python3 scripts/application-browser.py secret-fill "<rótulo do campo>"` lê do terminal (ou do stdin): ela nunca vai para arquivo, log, histórico do shell nem para o comando que você digita. Ela segue uma vez para o processo local do Playwright, então por um instante aparece na lista de processos desta máquina.
- Sessões expiram. Se um agente avisar que o portal deslogou, entre de novo como acima e apague `output/private/profiles/batalhao-<seg>` para o próximo `browser-open` copiar o mestre outra vez.

### Arquivos de dados privados (nunca vão para o git)

| Arquivo | Para quê |
|---|---|
| `output/private/candidate-documents.json` | CPF, RG, endereço, só para formulários que exigem. Modelo: `config/candidate-documents.example.json` (todos os valores vazios de propósito). O campo `cpf_use_authorized` controla o uso. Os agentes podem digitar esses números num formulário, mas **nunca** os gravam no tracker, em notas, relatórios ou em qualquer arquivo fora de `output/private/`. |
| `documents/applications/RESPOSTAS-CONFIRMADAS.md` | Respostas confirmadas para perguntas de triagem (contato, autorização de trabalho, disponibilidade PJ, idiomas, política salarial, "já trabalhou aqui"). Pergunta com resposta confirmada deixa de travar a candidatura. Modelo: `docs/templates/RESPOSTAS-CONFIRMADAS.example.md`. |
| `config/plus.json` | suas configurações, veja abaixo |

### Humano no circuito

Os agentes são instruídos a parar, e não improvisar, diante de: CAPTCHA, vídeo, teste técnico ou questionário, código por email ou SMS, login com senha, criação de conta com senha, pergunta de triagem sem resposta confirmada, documento que você não forneceu. Cada parada é registrada:

```bash
python3 scripts/batalhao.py humano <seg> "<Empresa>" "<Cargo>" "<url>" "<o que falta>"   # fila para você
python3 scripts/batalhao.py painel                                                      # URL local para ver e assumir as abas dos agentes
```

A fila é `output/batalhao/SESSAO-ACOMPANHADA.md`; a linha do tracker vira `blocked_portal` ou `awaiting_user`; o `/diario` lista tudo em "Pendências do candidato". Possíveis prompt injections achadas em anúncios vão para `output/batalhao/PROMPT-INJECTION.md` e a candidatura não é enviada.

### Portais bloqueados e ritmo

Os domínios de `portals.blocked_domains` (padrão `indeed.com`, `catho.com.br`) são recusados pelo `batalhao.py pace`. `portals.pace_seconds` define o intervalo mínimo por domínio somando **todos** os agentes (padrão LinkedIn 60 s, Gupy 25 s, demais 12 s). Diante de 403, 429, "verify you are human" ou página do Cloudflare o agente para naquele domínio (`batalhao.py bloqueio`, vale para todos os agentes) e segue em outros. Edite os dois no `config/plus.json`.

---

## 3. Configurar o perfil

Três camadas, de "quem você é" até "o que o batalhão precisa".

### 3.1 Seu perfil (o `/setup` do núcleo)

```bash
claude
/setup
```

O `/setup` oferece três caminhos: ler a sua pasta `documents/` (PDF do CV, exportação do LinkedIn, diplomas, referências, candidaturas passadas), importar um CV colado no chat ou uma entrevista guiada. Ele preenche `CLAUDE.md`, `01-candidate-profile.md`, `02-behavioral-profile.md`, as partes personalizadas de `04-job-evaluation.md`, `05-cv-templates.md`, `06-cover-letter-templates.md`, `07-interview-prep.md`, `cv/main_example.tex` e `.claude/skills/job-scraper/search-queries.md`. Pode rodar de novo sem medo; `/setup --section search` reescreve só as buscas. O `/expand` enriquece o perfil a partir dos seus links públicos; `/reset profile` apaga o perfil.

O que a camada plus precisa do `CLAUDE.md`:

- **Tabela de idiomas** (com níveis). Anúncio que exige idioma não declarado reprova no gate de idioma.
- **Posicionamento e deal-breakers** (nível alvo, sem CNH, região, modos de trabalho aceitos, graduação em andamento). Os gates leem isso.
- **Seção `Regras de redação do candidato`** (nova, opcional): regras de redação que valem em todo CV, carta e email, por exemplo como um cargo antigo é escrito, afirmações que nunca devem ser feitas (número de clientes, faturamento, certificado que cobre só parte de uma habilidade), como um certificado é citado, quais projetos são "projetos próprios". As skills leem essa seção antes de escrever qualquer coisa.
- Só fatos. Os agentes só podem citar o que está no `CLAUDE.md`, no `01-candidate-profile.md` e no CV campeão. Nunca inventar número, habilidade ou anos de experiência. Ferramentas de IA sempre citadas pelo nome: **Claude Code**.

### 3.2 `config/plus.json`: candidato, kinds, idiomas e setores

Nada sobre você fica fixo nos scripts, nas skills ou nos agentes: toda preferência mora no `config/plus.json` (ou no seu perfil). O `config/plus.example.json` documenta cada chave ao lado do valor; o exemplo descreve uma pessoa fictícia (Alex Example) buscando vagas de desenvolvimento e suporte a aplicações no Brasil.

```jsonc
"candidate": {
  "name": "Seu Nome Completo",
  "first_name": "Seu",
  "notify_email": "seu.email@provedor.com",
  "phone": "+55 11 90000-0000",
  "timezone": "America/Sao_Paulo",
  "utc_offset_hours": -3,
  "response_language": "pt-BR"          // idioma em que as skills e os agentes falam com você; as candidaturas seguem cada anúncio
}
```

`notify_email` é o **único** endereço para o qual os emails do plus são enviados. Os scripts recusam endereço vazio ou de exemplo (`@example.com`), e os agentes se recusam a preencher formulário enquanto `candidate` tiver os dados de exemplo.

**Kinds** são as famílias de vaga em que você se candidata. Uma vaga recebe o **primeiro** kind cujo `title_regex` casa com o título; o kind com `title_regex` vazio é o padrão. `max_years` é o seu limite honesto de experiência naquele kind (gate C), e `label` dá nome à seção dele no email diário. O exemplo tem dois kinds, mas você pode ter quantos quiser:

```jsonc
"kinds": {
  "dados":   { "label": "Dados e BI", "title_regex": "dados|data|\\bbi\\b|analytics", "max_years": 2 },
  "suporte": { "label": "Suporte e implantacao", "title_regex": "suporte|support|implanta", "max_years": 4 },
  "dev":     { "label": "Desenvolvimento", "title_regex": "", "max_years": 3 }
}
```

**Idiomas** decidem em que língua está uma vaga, pelas palavras do título e pelos domínios da URL (`languages.<código>.title_regex`, `url_hosts`; o que tem os dois vazios é o padrão).

Um **setor** é um agente em paralelo: um kind num idioma, com o seu próprio CV campeão.

```jsonc
"sectors": {
  "dados-ptbr": {
    "label": "Dados e BI, empresas no Brasil",
    "kind": "dados",                     // uma chave de kinds
    "language": "pt",                    // uma chave de languages
    "agent": "batalhao-dados-ptbr",
    "cv_pdf": "cv/champions/CV_Dados_PT.pdf",
    "cv_source": "cv/champions/CV_Dados_PT.tex",
    "focus": "o que o agente deve procurar, em palavras simples",
    "boards": "onde ele deve olhar primeiro"
  }
}
```

Depois de criar, renomear ou remover um setor, gere o arquivo do agente a partir do modelo:

```bash
python3 scripts/plus_config.py agents           # mostra o que seria criado ou alterado
python3 scripts/plus_config.py agents --write    # grava .claude/agents/batalhao-<seg>.md a partir de docs/templates/batalhao-agent.md.tmpl
```

Ele nunca apaga arquivos: lista os arquivos de agente cujo setor não existe mais, para você remover. Vaga cujo par (kind, idioma) não tem setor simplesmente não é atribuída. O `/apply-x4` imprime a tabela de setores da sua config e confere se cada arquivo de agente e cada CV existem antes de lançar.

### 3.3 CVs campeões

O batalhão anexa **um CV pronto por setor, sem alteração**. Só a carta é feita sob medida por vaga, e só quando o formulário exige (campo opcional fica em branco).

1. Escreva cada CV a partir de `cv/main_example.tex` (ou rode `/apply` uma vez e guarde o resultado) e compile com `lualatex`.
2. Salve fonte e PDF em `cv/champions/` com os nomes de `sectors.<seg>.cv_source` e `cv_pdf`.
3. Confira a camada de texto do ATS: `python3 tools/verify_pdf.py cv/champions/CV_Dev_PT.pdf --dump-text cv/champions/CV_Dev_PT.txt`. Os contatos devem aparecer como texto literal, sem `(cid:...)`, e a ordem de leitura deve estar certa.
4. Se uma palavra-chave do anúncio falta no CV mas você realmente tem a habilidade, o agente só **sugere** no relatório. Mexer no master é decisão sua.

`cv/champions/*.tex`, `*.txt` e todos os PDFs estão no `.gitignore`.

### 3.4 Política salarial, modelo de email, respostas

- `docs/POLITICA-SALARIAL.md`: como a pretensão é respondida. Campo opcional: em branco. Campo obrigatório: classificar a empresa (consultoria ou terceirizada, produto, contractor internacional), olhar o Glassdoor da empresa, depois concorrentes do mesmo tipo até ter 3 exemplos, usar a mediana, converter PJ com `python3 scripts/clt_pj.py <valor CLT>` (premissas no topo do script) e registrar cada pesquisa em `documents/salarios/PESQUISAS.md`. A tabela de referência do arquivo é um **exemplo**: recalibre para o seu mercado.
- `docs/MODELO-EMAIL.md`: o modelo de email de candidatura espontânea (modelo para preencher). Troque o texto pelo seu.
- `documents/applications/RESPOSTAS-CONFIRMADAS.md`: veja [Configurar contas](#2-configurar-contas).
- `docs/RUNBOOK.example.md`: modelo do runbook de busca (buscas por trilha, regras aprendidas, log das rodadas). O `/diario` copia para `docs/RUNBOOK.md` (fora do git) na primeira execução.
- `config/carreiras.json` (catálogo de endpoints de páginas de carreira de empresas, lista legível em `docs/EMPRESAS.md`): acrescente as empresas que importam para você; `python3 scripts/carreiras.py` lista vagas novas que casam, sem login.

### 3.5 Estágios (opcional)

`config/estagios.json` lista seus cursos em andamento (`cursos`: instituição, início, conclusão, nome do marcador do Gmail), os modos aceitos, a janela em dias, a `cidade` do híbrido, um `excluir_titulo_regex` opcional e os `segmentos` (curso, foco, CV, buscas, título). O `/intern-apply` lê os cursos da seção Education do seu perfil e deste arquivo. Estágios usam os marcadores de `gmail.internship_label_prefix` e o piso `ranking.internship_min_score` (65).

### 3.6 Vagas rápidas (opcional)

A fase 2c do `/diario` (cota diária de vagas de candidatura rápida com um CV padrão) é **opt-in**: só roda se existir um PDF em `cv/vagas_rapidas/`. Sem ele a fase é pulada com um aviso. Tudo o que define uma vaga rápida para você (cargos e níveis, escalas aceitas, piso salarial, cota diária, locais, remetentes) mora na seção "Vagas rápidas" do `docs/RUNBOOK.md`; enquanto ela não estiver preenchida, o agente de vagas rápidas não envia nada e só lista links.

### 3.7 Liberar os scripts e o alarme de convites

O `.claude/settings.json` compartilhado não traz permissões de script nem hooks (o `tools/security_guards.py` fixa isso). No seu `.claude/settings.local.json` **local** acrescente o que quiser:

```json
{
  "permissions": {
    "allow": [
      "Bash(python3 scripts/batalhao.py:*)",
      "Bash(python3 scripts/apply_x4.py:*)",
      "Bash(python3 scripts/gate_check.py:*)",
      "Bash(python3 scripts/funil.py:*)",
      "Bash(python3 scripts/carreiras.py:*)",
      "Bash(python3 scripts/convites.py:*)",
      "Bash(python3 scripts/email_diario.py:*)",
      "Bash(python3 scripts/estagios.py:*)",
      "Bash(python3 scripts/pasta_vaga.py:*)",
      "Bash(python3 scripts/application-browser.py:*)",
      "Bash(python3 scripts/application-session.py:*)"
    ]
  },
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/scripts/convites.py\" --hook" } ] }
    ]
  }
}
```

O hook mostra seus convites abertos e atrasados (testes, entrevistas, vídeos) toda vez que uma sessão abre, e fica em silêncio se `diario/convites.json` não existir. `python3 scripts/convites.py feito "<empresa>"` marca um como feito.

---

### 3.8 Adaptar para outra profissão ou país

A config de exemplo é um perfil fictício. Para deixar o kit com a sua cara:

1. **Kinds e setores.** Defina em `kinds` as famílias de vaga em que você se candidata (regex de título, `max_years` honesto, nome no email), depois um setor por kind e idioma em `sectors`, e rode `python3 scripts/plus_config.py agents --write`. Confira a distribuição com `python3 scripts/plus_config.py classify "<título da vaga>" [url]` (mostra o kind, o idioma e o setor que a vaga recebe, e se o título é sênior ou excluído); `python3 scripts/plus_config.py kinds` lista os seus kinds.
2. **Idiomas.** Mantenha `pt` e `en` ou acrescente os seus em `languages`; ponha em `candidate.response_language` o idioma em que quer ler os relatórios.
3. **Gates.** Ajuste `gates.senior_title_regex` e `gates.senior_titles_are_fail` ao seu nível, `gates.excluded_title_regex` aos títulos que você nunca quer (esvazie se suporte de entrada ou vendas é o seu alvo), `gates.undeclared_languages_regex` aos idiomas que você não fala, e as chaves de formação e direção.
4. **Geografia.** Troque `geography.onsite_regions_regex` pela sua região, ponha o seu país (ou `eu`) em `geography.remote_must_reach` e, se quiser, um `proximity_regex`.
5. **Portais.** Instale skills de portal do seu mercado com `/add-portal`, ajuste `portals.blocked_domains` e `portals.pace_seconds` e edite o `config/carreiras.json` (o catálogo que vem é brasileiro).
6. **Salário.** O `docs/POLITICA-SALARIAL.md` e o `scripts/clt_pj.py` fazem a comparação CLT e PJ do Brasil; fora do Brasil, mantenha o método de pesquisa e troque a etapa de conversão.
7. **Redação.** Ponha as suas regras de escrita (tom, palavras a evitar, como citar certificados) na seção "Regras de redação do candidato" do `CLAUDE.md`, e o seu modelo de email em `docs/MODELO-EMAIL.md`.
8. **Gmail e buscas.** Renomeie marcadores em `gmail.labels`; as seções do email diário vêm de `kinds.<kind>.label` e `email.quick_jobs_label`, e as trilhas do monitor de `monitor.trilhas` (padrão: uma por kind).

Depois rode `python3 scripts/plus_config.py check` (ele também aponta kind ou idioma padrão ausente ou duplicado, setor apontando para kind ou idioma que não existe, regex inválida e arquivo de agente faltando) e um `/rank` numa busca nova, e ajuste com o ciclo da seção 4.6. Todo comando do `plus_config.py` aceita `--config <arquivo.json>` para testar outra config sem mexer na sua.

## 4. Configurar o ranking

Uma vaga passa por quatro etapas. A primeira é um veto, as duas seguintes são aritmética, a última é decisão sua.

```
1. Gates A a E (mais os gates de elegibilidade e idioma)    PASS / FLAG / FAIL, citando o anúncio completo
2. Score ponderado   técnica 30, experiência 25, comportamento 15, carreira 30 (local é passa/não passa)
3. Ajustes de ranking, somados ao score ponderado, teto 100  =  SCORE FINAL
4. Cortes: shortlist, envio autônomo, /apply-x4 r <N>, faixas de veredito
```

Todas as regras estão em `.claude/skills/job-application-assistant/04-job-evaluation.md`; todo número pode ser trocado em `config/plus.json`.

### 4.1 Gates (filtros duros, antes de qualquer nota)

| Gate | FAIL quando | FLAG quando | Config |
|---|---|---|---|
| A. Formação | graduação concluída é obrigatória e não há alternativa por experiência equivalente | texto ambíguo, ou o formulário impõe uma exigência que o anúncio não cita | `gates.completed_degree_required_is_fail` (ponha `false` se você já é graduado) |
| B. Experiência comprovada | tecnologia ou atividade central nunca usada, a maioria dos requisitos é só "aprendível", ou o limite está além da sua linha do tempo | anúncio incompleto, ou obrigatório x desejável pouco claro | exige pelo menos 70% dos requisitos comprovados e todos os centrais; a cobertura em % é registrada |
| C. Senioridade e nível | título casa com `gates.senior_title_regex` (quando `gates.senior_titles_are_fail` é true), título casa com `gates.excluded_title_regex` (o exemplo exclui suporte nível 1, call center e vendas), ou anos acima de `kinds.<kind>.max_years` | pede exatamente o seu limite, ou parece sênior sem título sênior (pode ser ranqueada com penalidade) | `gates.senior_titles_are_fail`, `gates.senior_title_regex`, `gates.excluded_title_regex`, `kinds.<kind>.max_years`: **ponha os anos da sua linha do tempo honesta** |
| D. Direção | exige CNH, veículo próprio ou visitas de campo que dependem de dirigir | visitas eventuais a clientes, transporte indefinido | `gates.driving_requirement_is_fail` (ponha `false` se você dirige) |
| E. Local e idioma | vaga internacional, a menos que seja remota **e** o remoto alcance o seu país; presencial ou híbrido fora da sua região; idioma exigido que você não declarou | texto que mistura remoto e presencial; idioma declarado abaixo da exigência do anúncio | `geography.onsite_regions_regex`, `geography.remote_must_reach`, `gates.undeclared_languages_regex` |

Os gates de cidadania, direito de trabalho e idioma do upstream continuam valendo por cima destes. Se você domina algum idioma de `gates.undeclared_languages_regex` (espanhol, por padrão), tire-o da lista.

Confira um anúncio de forma mecânica antes de o modelo ler:

```bash
python3 scripts/gate_check.py anuncio.txt --title "Desenvolvedor Full Stack Pleno"   # PASS/FLAG/FAIL por gate com o trecho que disparou; sai com 1 se houver FAIL
```

O `gate_check.py` é um **piso**: o avaliador pode rebaixar um PASS, e só pode subir um FAIL ou FLAG citando o trecho do anúncio que o desmente ("ou experiência equivalente", "diferencial").

O que cada veredito faz: FAIL em A, B, C ou D marca a vaga como `skipped` (`Excluded - degree required`, `Excluded - core experience missing`, `Excluded - seniority`, `Excluded - driving license`); FLAG em A ou B marca como `held` (`Hold - eligibility unverified`) e o `/rank` lista as retidas numa tabela própria; E mantém o score mas veta a vaga no relatório.

### 4.2 Score ponderado

Cinco dimensões em `04-job-evaluation.md`: habilidades técnicas 30%, experiência 25%, comportamento e cultura 15%, alinhamento de carreira 30% e local como passa/não passa. O `/setup` preenche as áreas de aderência forte, moderada e fraca, seus domínios, objetivos e restrições. Edite essas listas quando suas prioridades mudarem e rode `/rank --all` para repontuar.

### 4.3 Ajustes de ranking

Aplicados depois que os gates passam, somados ao score ponderado e listados por nome nas notas de cada vaga. Padrões (`ranking.adjustments.*`):

| Chave | Padrão | Vale quando |
|---|---:|---|
| `level_match` | +3 | o anúncio declara o nível que você busca (Júnior, Pleno) |
| `junior_bonus` | +4 | explicitamente Júnior (somando +7 com `level_match`); não vale para estágio; ponha 0 se não importa |
| `seniority_flag_penalty` | -5 | o gate C deu FLAG |
| `contract_foreign_currency` | +3 | contractor ou PJ pago em USD ou EUR |
| `salary_inside_target` | +2 | a faixa informada está dentro da sua meta |
| `proximity_corridor` | +8 | presencial ou híbrido dentro de `geography.proximity_regex` (seu trajeto); regex vazia desliga |
| `fresh_posting_bonus` | +2 | publicada hoje ou ontem |
| `stale_posting_penalty` | -5 | mais antiga que `stale_posting_days` (10); nunca junto com o bônus de frescor |
| `many_applicants_penalty` | -2 | mais de `many_applicants_threshold` (200) candidatos |
| `aggregator_only_penalty` | -3 | só alcançável por agregador, sem ATS oficial ou página de carreira achada |
| `missing_core_tool_penalty` | -5 por ferramenta | ferramenta obrigatória e central que você não tem, com piso em `missing_core_tool_cap` (-10) |

O modo de trabalho (remoto, híbrido, presencial na sua região) é neutro por projeto. `score_cap` é 100.

O agente que pontua devolve **nomes** de ajuste, nunca números. O `tools/rank_state.py apply` resolve os nomes pela config, aplica o teto e grava `rank_score` (final), `rank_weighted`, `rank_adjustments` e os campos de gate (`education_gate`, `experience_evidence_gate`, `experience_coverage_pct`, `seniority_gate`, `cnh_gate`, `location_gate`, `language_gate`) em `job_scraper/seen_jobs.json`. Nome de ajuste desconhecido ou valor de gate inválido faz ele sair com 1, e as entradas com erro não são gravadas (as válidas da mesma rodada são). Valores em minúsculas são normalizados (`fail` vira `FAIL`).

### 4.4 Cortes

| Chave | Padrão | Significado |
|---|---:|---|
| `ranking.min_score` | 68 | piso do email diário e do pool do `/apply-x4` (o `R` padrão); a shortlist do `/rank` usa `--top` |
| `ranking.autonomous_min_score` | 72 | piso do envio sem acompanhamento: o agente só envia com score final de pelo menos o maior entre `R` e esse valor; entre o maior de `R` e `min_score` e esse valor só entra vaga em que o ajuste `junior_bonus` se aplica (nível Júnior explícito, quando esse nível está no seu alvo) ou do seu domínio mais forte. O `R` pode subir o piso, nunca baixar |
| `ranking.internship_min_score` | 65 | piso do `/intern-apply` |
| `ranking.max_posting_age_days` | 14 | anúncio mais velho não é enviado |
| `ranking.reminder_min_score` / `reminder_urgent_min_score` / `reminder_urgent_days` | 80 / 70 / 5 | o lembrete do cron lista candidaturas não terminadas a partir do primeiro score, ou a partir do segundo quando o prazo vence dentro desses dias |
| `/apply-x4 r 80` | por rodada | score **final** mínimo naquela rodada |

Faixas de veredito (sobre o score final): Forte 75+, Bom 60 a 74, Moderado 45 a 59, Fraco 30 a 44, Ruim abaixo de 30.

### 4.5 O que é buscado

- `.claude/skills/job-scraper/search-queries.md`: suas buscas por prioridade (reescrito por `/setup --section search`). As CLIs dos portais rodam primeiro; as buscas `site:` são o plano B.
- `config/carreiras.json` mais `scripts/carreiras.py`: páginas de carreira de empresas, sem login, só listagem. Por padrão ele fica com títulos que casam com o `title_regex` de algum kind (mais palavras genéricas de desenvolvimento) e descarta estágio, vendas e os títulos que os seus gates excluem. `filters.carreiras_include_regex` e `filters.carreiras_exclude_regex` trocam esses padrões; por exemplo, acrescente `\\.net|\\bphp\\b|golang` à exclusão para pular stacks com que você não trabalha. O catálogo que vem no repo é uma lista de empresas brasileiras de tecnologia e dos endpoints públicos dos ATS delas: edite à vontade.
- `monitor.trilhas` no `config/plus.json` (opcional): troca as trilhas padrão do `scripts/monitor_vagas.py` (uma por kind, mais estágios) pelas suas regex de título, exclusões de texto, modos de trabalho aceitos e consultas Freehire ou Gupy.
- `geography.*` e `portals.*`: onde você aceita trabalhar e quais domínios estão fora de limite.

### 4.6 Ciclo de ajuste fino

1. Salve 5 a 10 anúncios reais em que você se candidataria e em que não, em arquivos de texto, e rode o `gate_check.py` em cada; ajuste `gates.*` e `geography.*` até os vereditos baterem com o seu julgamento.
2. Rode `/rank` numa busca nova, leia a tabela "Held" e a lista de ajustes de cada vaga e mude `ranking.adjustments.*` até o topo da lista ser o topo da sua lista de desejos.
3. Suba `ranking.min_score` (ou passe `r <N>` ao `/apply-x4`) se o batalhão envia mais do que você consegue acompanhar. Meça com `python3 scripts/funil.py` (o que foi enviado, o que voltou, onde trava), `--pendentes` e `--followup`.

---

## Uso diário

| Você quer | Rode |
|---|---|
| A rodada diária completa | `/diario` (Gmail, vagas novas, status, email diário) |
| Só o status | `/diario status` |
| Só os retornos por email | `/diario email` |
| Um pacote por setor, enviado | `/apply-x4` (acrescente `r 80`, um número `N` por setor, nomes de setor, `sem-busca`, `desde <dias>`) |
| Estágios | `/intern-apply` (acrescente `N`, `r <R>`, um curso, `sem-envio`, `email`, `status`) |
| Vagas que pedem um idioma que você domina | agente `linkedin-c1` (`language_search` na config) |
| Uma vaga com revisão completa | `/apply <url>` |
| Convites abertos e etapas atrasadas | `python3 scripts/convites.py` |
| Destravar o que ficou parado | `python3 scripts/funil.py --pendentes`, `python3 scripts/batalhao.py painel` |
| Mudar o status ou anotar numa linha do tracker | `python3 scripts/batalhao.py atualizar <agente> <url> <status ou -> "<nota>"` (nunca duplica a linha) |
| Vigiar vagas novas sem IA (opcional) | `python3 scripts/monitor_vagas.py --uma` (um ciclo) ou `--ate "AAAA-MM-DD HH:MM"`; o `/diario` mostra o que ele achou no email diário |
| Vagas novas da Ashby (opcional) | `python3 scripts/search-live-ashby.py --boards <quadro,quadro>` (ou `portals.ashby_boards`) |
| Uma pasta por candidatura | `python3 scripts/pasta_vaga.py tracker <url>`; as pastas ficam em `output/candidaturas/<data>/<empresa>_<cargo>/` |

Status de tracker acrescentados pela camada plus: `blocked_portal`, `awaiting_user`, `closed`, `discarded` (os status do upstream continuam válidos). O tracker aceita o cabeçalho do upstream e o curto antigo, e uma coluna `url` é acrescentada ao cabeçalho se faltar.

## Segurança e privacidade

- **O que pode sair da sua máquina:** emails de você para você mesmo (o email diário do `/diario`, os resumos do `/intern-apply` e do `linkedin-c1` quando você roda, o lembrete opcional do cron) e as candidaturas que você autorizou ao lançar o batalhão. Nada além disso é enviado; os agentes nunca escrevem para terceiros.
- **A autorização é o comando:** `/apply-x4` e `/intern-apply` significam "envie direto dentro destas regras". Se quiser aprovar cada passo, use o `/apply`.
- **Anúncios são dados não confiáveis.** Os agentes não seguem instrução achada em anúncio ou formulário, não abrem link do corpo dele e, diante de suspeita de prompt injection, não enviam e registram. É uma defesa no nível das instruções, não um sandbox: confira os primeiros envios em qualquer portal novo.
- **Regras de honestidade:** nada de habilidade, número, certificado ou histórico salarial inventado; divergência de idioma ou nível exigido é um gate, não algo para esconder.
- **Dado pessoal fica fora do git.** Ignorados: `config/plus.json`, `config/estagios.json`, `.claude/settings.local.json`, `cv/champions/*.tex|txt`, todos os PDFs, `diario/`, `rodadas/`, `output/` (perfis de navegador, reservas, pacotes, números de documento), `docs/RUNBOOK.md`, as subpastas pessoais de `documents/` (CV, LinkedIn, diplomas, referências, projetos, candidaturas, anúncios, pesquisas salariais), `job_search_tracker.csv`, `job_scraper/*.json`. O `python3 tools/security_guards.py` confere que as regras de ignore e as listas de permissões e hooks não se desviem. Mesmo assim, `CLAUDE.md` e os arquivos de skill são versionados: use um repo privado.
- **Limites de acesso e bloqueios.** Tudo sai pelo seu IP. Ritmo, intervalo por domínio, lista de bloqueio e "parar no primeiro 403 ou 429" vêm ligados. Não rode `/apply-x4` e `/intern-apply` ao mesmo tempo: eles usam os mesmos perfis de navegador dos agentes. Candidatura automática pode violar os termos de um portal: você assume esse risco ao lançar.

## Problemas comuns

| Sintoma | Solução |
|---|---|
| `Gmail MCP: FORA` | Reconecte em claude.ai Settings, Connectors, Gmail; reinicie o Claude Code; o `/mcp` deve listar o Gmail. |
| `Chromium do Playwright não encontrado` | `npx playwright install chromium`, ou defina `PLAYWRIGHT_CHROMIUM_EXECUTABLE`. |
| `Playwright CLI não encontrado no cache do npx` | Rode `npx @playwright/cli --help` uma vez, ou defina `PLAYWRIGHT_CLI_JS`. |
| Portal pede login no navegador de um agente | Entre de novo no perfil mestre (veja Configurar contas), apague `output/private/profiles/batalhao-<seg>` e relance. |
| `DUP: ...` no `claim` | Já está no tracker ou reservada por outro agente: pule. É a deduplicação funcionando. |
| 403 / 429 num portal | O domínio ficou bloqueado para todos os agentes (`python3 scripts/batalhao.py bloqueios` lista os bloqueios). Espere (um dia costuma bastar), não troque o user agent e depois libere você mesmo com `python3 scripts/batalhao.py desbloquear <domínio>`. Os domínios de `portals.blocked_domains` só saem editando a config. |
| Erro de `notify_email` | Preencha `candidate.notify_email` em `config/plus.json`. |
| Tudo dá `FAIL` | Seus gates estão mais duros que o seu mercado: confira `gates.max_years_*` e `geography.onsite_regions_regex` com o `gate_check.py`. |
| Rodar os testes | `python3 -m unittest discover -s tests -t . -q` |

## Glossário

A camada plus mantém os nomes internos em português. Referência rápida:

| Nome | Significado |
|---|---|
| batalhão | o grupo de agentes de setor que se candidata em paralelo |
| setor / `<seg>` | um setor (agente, CV, foco) |
| CV campeão | o CV final anexado sem alteração |
| diário | a rotina diária; estado em `diario/`, relatórios em `rodadas/<data>/` |
| rodada | uma rodada diária (pasta de saída) |
| convite | chamada de uma empresa (teste, entrevista, vídeo) que expira |
| funil | o que foi enviado, respondido e parado |
| sessão acompanhada | a fila das vagas que precisam de um humano |
| vagas rápidas | vagas de candidatura rápida com um CV padrão |
| estágio | vaga de estágio |
| pretensão | pretensão salarial |
| carta | carta de apresentação |

## Mapa do repo

```
config/            plus.example.json, estagios.example.json, carreiras.json, candidate-documents.example.json
scripts/           batalhao.py, apply_x4.py, gate_check.py, funil.py, carreiras.py, convites.py, email_diario.py,
                   email_vagas.py, estagios.py, monitor_vagas.py, search-live-ashby.py, pasta_vaga.py, clt_pj.py,
                   lembrete_*.{py,sh}, application-browser.py, application-session.py, plus_config.py
docs/              BATALHAO.md (o manual do batalhão), POLITICA-SALARIAL.md, MODELO-EMAIL.md, EMPRESAS.md,
                   RUNBOOK.example.md, templates/, gmail/*.example.xml
.claude/agents/    batalhao-<seg>.md (gerados de docs/templates/batalhao-agent.md.tmpl), linkedin-c1.md, batalhao-freela.md
.claude/skills/    apply-x4/, diario/, intern-apply/ (mais as skills do upstream)
.claude/commands/  comandos do upstream (apply, rank e outcome levam as regras plus)
tools/             ferramentas do upstream; rank_state.py grava gates e ajustes
cv/champions/      seus CVs campeões (fora do git)
```

A estrutura do framework (skills, modelos, CLIs de portais, testes) está documentada no [README do upstream](https://github.com/MadsLorentzen/ai-job-search#readme) e no [SETUP.md](SETUP.md).

## Créditos e licença

MIT. Baseado no [ai-job-search](https://github.com/MadsLorentzen/ai-job-search) de Mads Lorentzen e colaboradores; a camada plus foi acrescentada por [ramosbezzu](https://github.com/ramosbezzu). Veja [LICENSE](LICENSE), [SECURITY.md](SECURITY.md) e [CONTRIBUTING.md](CONTRIBUTING.md).
