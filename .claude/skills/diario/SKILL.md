---
name: diario
description: >
  Rotina diária da busca de emprego: valida o Gmail MCP, prepara os marcadores do Gmail,
  varre o email atrás de retornos de candidaturas, roda a busca de vagas novas (subagente),
  manda ao próprio candidato (candidate.notify_email) o email diário com os links das vagas
  (marcador gmail.labels.daily_links) e entrega o status consolidado de onde
  estamos. Gatilhos: /diario, "rodada diária", "varredura do email", "status do dia",
  "como estamos hoje".
---

# /diario: varredura do Gmail + vagas novas + status

Fases 1 (Gmail) e 2 (busca) rodam em paralelo; a fase 3 consolida tudo e a fase 4 envia o email de links.
**Modo links (padrão):** o candidato se candidata; o /diario manda os links. A fase 2b (preencher formulários) não roda por padrão, só com `retomar`.
Responda no idioma de `candidate.response_language` (config/plus.json) e siga a seção "Regras de redação do candidato" do CLAUDE.md.

## Configuração lida

`config/plus.json` (se não existir, `config/plus.example.json` só para ler padrões, sem enviar nada):
- `candidate.notify_email`: o único destinatário do email diário (o próprio candidato). Se faltar, estiver vazio ou for um endereço de exemplo (terminado em `@example.com`), a fase 4 grava o HTML e **não envia**.
- `candidate.timezone` e `candidate.first_name`: data de hoje e tratamento nos textos. `candidate.response_language`: idioma do relatório e do corpo do email diário.
- `gmail.label_prefix` e `gmail.internship_label_prefix`: prefixos dos marcadores. `gmail.labels.<chave>`: o nome de cada marcador (chaves `open`, `action_required`, `closed`, `paused`, `talent_pool`, `quick_jobs`, `invitation_open`, `invitation_lost`, `underqualified`, `stale`, `daily_links`, `internship_links`). Nome completo = `<gmail.label_prefix>/<gmail.labels.<chave>>` (estágios: `<gmail.internship_label_prefix>/<gmail.labels.<chave>>`). Nesta skill, `P/<chave>` e `I/<chave>` abreviam esses nomes completos; o nome real é sempre o da config.
- `kinds` (`label` de cada kind) e `email.quick_jobs_label`: seções do email diário.
- `ranking.min_score`: corte de "vagas novas" na fase 3; `sectors`, `kinds`, `geography`, `gates`, `portals`: usados pelo subagente de busca.

## Caminhos fixos

Rodar tudo a partir da raiz do repositório (caminhos relativos a ela).
- Tracker: `job_search_tracker.csv` (colunas conforme o cabeçalho do arquivo: o do template upstream mais `url` no fim; os scripts aceitam também o cabeçalho curto antigo)
- Vagas vistas: `job_scraper/seen_jobs.json` (formato `{"seen": {<id>: {...}}}`)
- Runbook da busca: `docs/RUNBOOK.md` (cópia pessoal; se não existir, criar copiando `docs/RUNBOOK.example.md`)
- Pendências de envio: `python3 scripts/funil.py --pendentes` (lê o tracker)
- Estado e relatórios desta skill: `diario/state.json` e `diario/<YYYY-MM-DD>.md`

Data de hoje sempre no fuso `candidate.timezone` (padrão `America/Sao_Paulo`): `TZ=<candidate.timezone> date +%F`.

## Argumentos

- nada: fases 1, 2, 2c, 3 e 4
- `rapidas`: só fase 2c; `sem-rapidas`: pula a fase 2c
- `email`: só fase 1 + fase 3
- `vagas`: só fase 2 + fase 3 + fase 4
- `status`: só fase 3 (sem Gmail, sem busca)
- `retomar`: só fase 2b + fase 3 (adianta as candidaturas não terminadas e manda o link do navegador)
- `completo`: fases 1 a 4 + pacote de cada vaga nova acima do corte pelas regras do batalhão: CV campeão do setor sem alteração e carta sob medida (compilada e verificada pelo checklist do `CLAUDE.md`) só quando o formulário exige carta
- `desde YYYY-MM-DD`: força a janela do Gmail nesta execução

## Fase 0: preparação (rápida, no fio principal)

1. Ler `diario/state.json`; se não existir, criar com
   `{"last_gmail_sweep": null, "processed_message_ids": [], "last_run": null}`.
   Manter no máximo os 1500 ids mais recentes em `processed_message_ids`.
2. Ler o tracker e montar:
   - **abertos**: status fora de `rejected`, `closed`, `withdrawn`, `discarded`, `hired`, `offer_declined`, `no_response` (aceitar também as grafias antigas com espaço, `offer declined` e `no response`)
   - **processos ativos**: status que começam com `interview`, ou `offer`
   - **aguardando o candidato**: `drafted`, `awaiting_user`, `blocked_portal`

   (`blocked_portal`, `awaiting_user`, `closed` e `discarded` são status acrescentados por este conjunto de scripts além do vocabulário do upstream.)
3. Disparar a fase 2 (subagente em segundo plano) ANTES de começar a fase 1, para rodarem em paralelo.

## Fase 1: Gmail MCP (fio principal)

### 1.0 Preparar marcadores (também é o teste de vida do MCP)
1. Carregar as ferramentas com `ToolSearch`:
   `select:mcp__claude_ai_Gmail__list_labels,mcp__claude_ai_Gmail__create_label,mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,mcp__claude_ai_Gmail__get_message,mcp__claude_ai_Gmail__label_thread,mcp__claude_ai_Gmail__unlabel_thread,mcp__claude_ai_Gmail__send_message,mcp__claude_ai_Gmail__mark_thread_spam`.
2. Chamar `list_labels`. Se falhar, ir para 1.1 (MCP fora).
3. Montar os nomes completos a partir da config: com `P = gmail.label_prefix`, a raiz `P` e `P/<gmail.labels.<chave>>` para cada chave de `gmail.labels` da seção "Configuração lida", menos `internship_links`, que é da árvore de estágios (chave ausente na config usa o padrão de `config/plus.example.json`). Conferir pelo **nome** quais já existem em `list_labels`.
   Para cada nome que faltar, `create_label`, sempre do mais curto para o mais longo: um nome com `/` precisa do pai criado antes (a raiz `P` antes dos filhos; se um nome de `gmail.labels` tiver `/`, como o `action_required` do exemplo, que fica sob o de `open`, o pai vem primeiro). Depois repetir `list_labels` e montar, **só em memória na conversa**, o mapa chave -> nome completo -> id.
4. Os ids são da conta do candidato e não valem para outra: **nunca gravar id de marcador em arquivo do repositório**, nem em `diario/state.json`. Em toda chamada de `label_thread`/`unlabel_thread`, usar o id do mapa em memória; se a sessão for retomada depois, refazer o `list_labels`.
5. Marcadores de estágio (`I = gmail.internship_label_prefix`, mesmas chaves de `gmail.labels`) são preparados pelo `/intern-apply`; aqui só conferir que `list_labels` os mostra, para usar na varredura, e pôr no mapa em memória os que existirem.

### 1.1 Validação do MCP
- `list_labels` funcionou: registrar "Gmail MCP: OK" no relatório.
- Falhou ou as ferramentas não existem: registrar "Gmail MCP: FORA" com o erro, orientar a reconectar em claude.ai > Settings > Connectors > Gmail, pular o resto da fase 1 e seguir. Nunca tentar IMAP ou outro canal.

### 1.2 Janela de busca
`desde` do argumento; senão `last_gmail_sweep` (formato `after:YYYY/MM/DD`, recuando 1 dia por segurança); senão `newer_than:7d`.

### 1.3 Consultas (todas com `-in:sent -in:drafts`, `pageSize: 50`, paginar até acabar)
1. **Empresas abertas**: grupo OR com os nomes das empresas dos abertos, entre aspas, normalizados (sem "Ltda", "S.A.", "Inc", parênteses de cliente).
2. **ATS e portais**: `{from:gupy.io from:gupy.com.br from:inhire.app from:inhire.com.br from:solides.com.br from:quickin.io from:greenhouse.io from:lever.co from:ashbyhq.com from:workablemail.com from:workable.com from:smartrecruiters.com from:huntflow.io from:mindsight.com.br from:kenoby.com from:vagas.com.br from:infojobs.com.br from:catho.com.br from:jobs-noreply@linkedin.com from:typeform.com}`
3. **Palavras-chave**: `{"processo seletivo" candidatura entrevista "teste técnico" "desafio técnico" "próxima etapa" infelizmente "application" interview "next steps" assessment "thank you for applying" "obrigado por se candidatar"}`

Juntar os threads das três consultas sem duplicar. Pular threads cujas mensagens já estejam todas em `processed_message_ids`. Para os demais, `get_thread` com conteúdo completo: nunca classificar só pelo snippet.

### 1.4 Classificação de cada mensagem nova
| Classe | Sinal típico | Proposta no tracker |
|---|---|---|
| ENTREVISTA / TESTE | agendar conversa, entrevista, teste técnico, desafio, assessment, link HackerRank/Codility | status `interview`; a etapa vai nas notas (por exemplo "teste técnico até DD/MM") |
| OFERTA | proposta, offer letter | `offer` (nunca propor `hired` ou recusa; é decisão do candidato) |
| REJEIÇÃO | "seguir com outros candidatos", "não seguiremos", "not selected", "other candidates" | `rejected` com a data do email |
| CONFIRMAÇÃO | "recebemos sua candidatura", "application received" | `drafted`/`awaiting_user` -> `applied` com a data do email; em `applied` é ruído |
| AÇÃO PENDENTE | código de verificação, completar cadastro, responder formulário, vídeo | sem mudança de status; listar como ação do candidato com prazo, se houver |
| SEM VÍNCULO | parece vaga mas não casa com nenhuma linha do tracker | sem mudança; listar (pode ser candidatura não registrada) |
| FORA DO FOCO | alertas genéricos, newsletters, vagas fora do perfil | só contar |

Regras fixas:
- Spam: `mark_thread_spam` só para golpe ou lixo evidente. Remetente de empresa, agência ou ATS com a qual há candidatura, convite ou vaga rápida **nunca** vai para o spam. Com a fase 2c ativa, email real de vaga rápida recebe o marcador `P/quick_jobs` e segue para a fase 2c.
- Nunca enviar, responder ou encaminhar email a terceiros. Os únicos emails que o projeto envia vão para o próprio candidato, sempre só para `candidate.notify_email`: o email diário de links da fase 4, o email de estágios do `/intern-apply` (quando roda), o resumo do agente `linkedin-c1` (quando roda) e o lembrete opcional do cron `scripts/lembrete_8h.sh`. Rascunho só se o candidato pedir, e sem anexo (anexos via MCP podem corromper o PDF).
- Conflito (ex.: rejeição chegando para quem está em `interview`, ou dois sinais opostos): não propor, listar em "revisão manual".

### 1.5 Atualização automática do tracker
Comportamento padrão: **o que vier do email é gravado direto no tracker, sem pedir "aprova"**. Se o candidato preferir revisar antes, ele diz "proponha, não grave" e a skill só lista as mudanças.
1. Antes da primeira escrita do dia, backup em `output/private/job_search_tracker.backup-<AAAAMMDD>.csv`.
2. Aplicar as classes ENTREVISTA, OFERTA, REJEIÇÃO, CONFIRMAÇÃO e encerramento ("vaga preenchida", "processo finalizado/encerrado" -> `closed`) na linha certa com `python3 scripts/batalhao.py atualizar diario "<url da linha>" <novo status> "<sinal> (email '<assunto>')"` (grava sob o lock e acrescenta "DD/MM/AAAA: ..." em `notes`). Linha sem URL: alterar à mão sob o lock (passo 5), com a mesma nota.
3. SEM VÍNCULO que seja claramente candidatura do candidato (confirmação de envio, retorno de empresa): criar a linha nova com o status que o email indica e a nota "Registrada a partir do Gmail". Escrever com `csv.DictWriter` usando os próprios `fieldnames` do arquivo (campos que o arquivo não tem ficam de fora; os que faltam na linha ficam vazios), URL na coluna `url` e `source` como texto livre. Se o cabeçalho não tiver `url`, acrescentar `url` ao fim do cabeçalho, sem mexer nas linhas.
4. Continuam sem escrita automática: conflitos (ex.: rejeição para quem está em `interview`), linhas ambíguas (mais de uma vaga da mesma empresa casando) e qualquer decisão do candidato (`hired`, recusa de oferta). Esses vão para "revisão manual" no relatório.
5. Concorrência com o batalhão: escrever o tracker segurando o lock de `output/batalhao/.lock` (mesmo `fcntl.flock` usado por `scripts/batalhao.py`).
6. No relatório, a tabela vira `# | Empresa | Vaga | Sinal | Status antigo -> novo | Email`, já aplicada. Adicionar os ids processados ao `state.json`.

### 1.6 Marcadores do Gmail
Todos referidos pela chave de `gmail.labels`: `P/<chave>` é o nome completo `<gmail.label_prefix>/<gmail.labels.<chave>>`, e o id vem do mapa em memória da seção 1.0. Os de situação são:
`P/open` (candidatura em andamento), `P/closed` (processo encerrado), `P/paused` (processo pausado), `P/talent_pool` (ficou no banco de talentos da empresa), `P/quick_jobs` (todas as vagas rápidas da fase 2c; soma com `P/invitation_open` quando há convite).
Os filtros do Gmail (exemplos em `docs/gmail/*.example.xml`, para importar em Gmail > Configurações > Filtros; os nomes de marcador neles têm de bater com `gmail.label_prefix` e `gmail.labels`) só ADICIONAM marcador. A cada varredura, manter um marcador de situação por thread, pelo estado mais recente:
- thread que recebeu encerramento: `label_thread` `P/closed` e `unlabel_thread` `P/open` e `P/paused`;
- pausada que voltou a andar: tirar `P/paused`, pôr `P/open`;
- thread de candidatura sem marcador: aplicar o certo.
- `P/action_required` (vermelho): a empresa espera uma ação do candidato ainda pendente (agendar/confirmar entrevista, teste, vídeo, responder, completar cadastro, código). Ao aplicar, tirar `P/open`. Quando ele agir (resposta dele no thread ou email posterior avançando) ou o prazo vencer: tirar o marcador e voltar para `P/open` (ou `P/closed` se encerrou). O filtro `filtro-exige-sua-acao` marca os novos; os threads com esse marcador abrem a seção "Ação urgente" do relatório, com prazo e link.
- `P/invitation_open` (vermelho): a EMPRESA chamou para uma etapa (teste, questionário, entrevista por chat ou vídeo, agendamento, fit cultural) e o candidato ainda não fez. É mais estreito que `P/action_required`, que acumula ruído (candidatura não finalizada, código de segurança) e esconde convites. Ao aplicar: tirar `P/open` e `P/action_required` e registrar em `diario/convites.json` (empresa, vaga, etapa, recebido, prazo do email ou `null`, link direto da etapa, thread). Sem prazo no email, vale prazo de 3 dias. Quando o candidato fizer: `python3 scripts/convites.py feito "<empresa>"`, tirar `P/invitation_open` e voltar para `P/open`.
- `P/invitation_lost` (preto): convite com prazo vencido, dado como desistente ou parado há mais de 30 dias. Trocar `P/invitation_open` por `P/invitation_lost` e marcar `perdido` no `convites.json`. Serve para medir o desperdício; não entra em "ação urgente".
- O filtro `filtro-convite-aberto` marca os novos (marcador, estrela, importante). Toda varredura confere mesmo assim: convite real sem o marcador recebe o marcador; email marcado que não é convite perde o marcador.
- Alerta: `python3 scripts/convites.py` lista os abertos com atraso. A lista abre o relatório do dia, antes de tudo, e o batalhão não busca vaga nova enquanto houver convite aberto atrasado sem o candidato ter sido avisado no relatório. Aviso automático na abertura de qualquer sessão: ver "Hook opcional de convites" no fim desta skill.
- `P/underqualified`: decisão manual do candidato. Nunca aplicar nem remover automaticamente; threads com esse marcador ficam fora das outras regras e do relatório de ação.
- `P/stale` (cinza): thread de `P/open` sem movimento há mais de 30 dias. A cada varredura, passar até 15 das mais velhas de `P/open` para `P/stale` (nunca processo ativo, isto é, status `interview` ou `offer`). Email novo na thread volta para `P/open`. Status do tracker não muda por isso.
- **Estágios**: email de candidatura a estágio usa a árvore `I = gmail.internship_label_prefix` no lugar de `P`, com as mesmas chaves (tabela em `../intern-apply/SKILL.md`): um marcador de situação (`I/invitation_open`, `I/action_required`, `I/open`, `I/closed`) mais o do curso (o `marcador_gmail` do curso em `config/estagios.json`). Convite de estágio entra no `convites.json` com `"tipo": "estagio"`. O email da fase 4 inclui os estágios, em seções próprias.
Só marcar e desmarcar (`label_thread`, `unlabel_thread`); nunca arquivar, apagar ou marcar como lido.

## Fase 2: busca de vagas novas (subagente em segundo plano)

Lançar um único `Agent` (`subagent_type: general-purpose`, `run_in_background: true`) com o brief de `busca-agente.md` (nesta pasta), trocando `{{HOJE}}` pela data de hoje. O subagente faz scrape, dedupe, verificação anti geo-spoofing e ranking (gravando as vagas como `new` sob o lock de `output/batalhao/.lock` e pontuando pelo `tools/rank_state.py apply`, como o /rank), atualiza `seen_jobs.json`, a fila do dia e a seção da rodada no runbook (`docs/RUNBOOK.md`), e devolve só a tabela compacta. Não repetir no fio principal o que foi delegado; esperar a notificação.

Com `completo`: depois que o subagente voltar, preparar o pacote de cada vaga acima do corte pelas regras do batalhão (`docs/BATALHAO.md`, passo 4 do fluxo por vaga): o CV do pacote é o campeão do setor (`sectors.<seg>.cv_pdf`), sem alteração, nunca um CV novo por vaga; carta sob medida, compilada e verificada pelo checklist do `CLAUDE.md`, só quando o formulário exige carta (campo opcional ou inexistente = sem carta). Fatos só do perfil e do master `sectors.<seg>.cv_source`, Claude Code citado pelo nome, seção "Regras de redação do candidato" do `CLAUDE.md` respeitada, se existir. O `completo` não envia nada: as vagas seguem no email da fase 4.

## Fase 2b: retomar candidaturas não terminadas

O candidato pode querer deixar vagas começadas como lembrete: a skill avança até a parte que travou e manda só o link do navegador interno. **Não roda por padrão**: só com o argumento `retomar` (fase 2b + fase 3).

1. **Lista.** `python3 scripts/funil.py --pendentes` (status `awaiting_user`, `blocked_portal`, `drafted`, por score) mais os convites abertos da fase 1 (teste, vídeo, entrevista assíncrona, chat de triagem). Convites vêm primeiro. Tirar da lista: vaga fechada, nível acima do perfil, e o que tem mais de 30 dias.
2. **Resolver sozinho o que não precisa do candidato.** Pergunta que consta como confirmada em `documents/applications/RESPOSTAS-CONFIRMADAS.md`: responder, enviar pelo fluxo do `docs/BATALHAO.md` (com pacote e pretensão pela `docs/POLITICA-SALARIAL.md`) e passar a linha para `applied` com `python3 scripts/batalhao.py atualizar retomada "<url>" applied "enviada via <portal>; confirmação: <texto curto>"`. Vaga que saiu do ar: `atualizar retomada "<url>" closed "vaga fora do ar"`.
3. **Adiantar o resto até a trava.** Lançar um `Agent` (`subagent_type: general-purpose`, `run_in_background: true`) que segue o `docs/BATALHAO.md` com a sessão `retomada`
   (`python3 scripts/batalhao.py browser-open retomada`; todo comando de navegador por `python3 scripts/batalhao.py nav retomada <comando> [args]`, nunca `export APPLICATION_BROWSER_SESSION=...`, que não passa de uma chamada do Bash para a outra).
   Até **6 vagas por dia**, as de maior score. Para cada uma:
   - conferir que a vaga segue ativa; `pace` antes de cada acesso;
   - abrir em **aba própria** (`nav retomada tab-new <url>`), preencher tudo que é fato confirmado, anexar o CV campeão (e a carta, quando o formulário exige carta), e parar exatamente no ponto que exige o candidato (CAPTCHA, código por email, login com senha, vídeo, teste, pergunta "a confirmar");
   - **não fechar a aba nem o navegador**: o formulário preenchido fica vivo para o candidato terminar. Não clicar em Enviar quando o envio dispara CAPTCHA ou código;
   - anotar na linha do tracker, sem mudar o status: `python3 scripts/batalhao.py atualizar retomada "<url>" - "retomada, parada em <o que falta>"` (o script põe a data na frente).
   O agente devolve, por vaga: aba N, empresa, vaga, o que já está preenchido, o que falta, link da vaga.
4. **Link do navegador.** `python3 scripts/batalhao.py painel` imprime `http://localhost:9323` (painel do Playwright: mostra as abas da sessão `batalhao-retomada` ao vivo e deixa o candidato assumir mouse e teclado). O link só funciona na máquina dele e enquanto a sessão estiver aberta. Mandar esse link no relatório. Login com senha, CAPTCHA e código de verificação são sempre digitados pelo candidato no painel; nunca pedir senha no chat.
5. **Depois que ele avisar que terminou** ("feito", "enviei"): conferir a confirmação de cada aba, passar a linha para `applied` com `python3 scripts/batalhao.py atualizar retomada "<url>" applied "enviada pelo candidato no painel"`, e fechar com `batalhao.py browser-close retomada` e `batalhao.py painel fechar`. Na execução seguinte, se a sessão ainda estiver aberta, reaproveitar as abas em vez de preencher de novo.

Sem sessão viva (máquina reiniciou, formulário expirou), o item volta para a lista do dia seguinte.

## Fase 2c: cota de vagas rápidas (opt-in pela pasta do CV padrão)

Vagas rápidas são vagas fora da busca principal, de candidatura simples, que o candidato decide aceitar enquanto a busca principal anda. A fase roda no /diario completo **somente se o candidato criou um CV padrão para esse tipo de vaga**: o PDF em `cv/vagas_rapidas/` (o opt-in). Sem PDF nessa pasta, a fase é pulada com um aviso no relatório. Tudo o que define essas vagas (tipos de cargo e níveis, escalas, piso salarial, cota diária, locais, remetentes de email que contam como vaga rápida) vem da seção "Vagas rápidas" do `docs/RUNBOOK.md`, nunca desta skill; sem cota no runbook, vale 1 envio por dia, no máximo 2. O CV padrão vai sem alteração, e o envio automático vale só para essas vagas, dentro dessas preferências.
1. Na fase 1, os emails reais desse tipo (dos remetentes que o runbook listar, por exemplo agências de recrutamento) ganham `P/quick_jobs`; empresa, vaga, data e link vão para `output/batalhao/rapidas/leads.md`. Isca de agregador (alertas de vagas, "vagas para você") não entra.
2. Depois da fase 1, lançar um `Agent` (`general-purpose`, segundo plano) com o brief `vagas-rapidas.md`. Não rodar se a cota do dia já saiu (linhas `[batalhao:rapidas]` `applied` com a data de hoje).
3. Conferir confirmação no portal, no tracker e no Gmail. Email de vaga rápida recebe `P/quick_jobs`. Elas não entram no score, no funil nem nas listas de vagas dos kinds; saem na seção `email.quick_jobs_label` do email da fase 4 e na seção "Vagas rápidas" do relatório.

## Fase 3: status consolidado

Escrever `diario/<hoje>.md` e mostrar no chat a mesma estrutura, enxuta:

```
# Diário AAAA-MM-DD

## Saúde
Gmail MCP: OK/FORA | Busca: N buscas, M inéditas, K lidas | Última rodada anterior: <data>

## Convites abertos (fazer primeiro)
<saída de `python3 scripts/convites.py`: empresa, etapa, atraso, link direto. Se zero, dizer "nenhum convite aberto".>

## Ação urgente (hoje)
- entrevistas/testes com prazo, códigos de verificação, ofertas

## Retornos do email (já aplicados no tracker)
| # | Empresa | Vaga | Sinal | Status antigo -> novo | Email |

## Vagas novas (acima do corte `ranking.min_score`), com link de aplicação
| Score | Vaga | Empresa | Regime | Gaps | Aplicar |

## Funil
Saída de `python3 scripts/funil.py`: enviadas, retorno, convites, convites perdidos,
paradas esperando humano, e a tabela por canal. Não recalcular à mão.

## Vagas rápidas (CV padrão; só com a fase 2c ativa)
enviadas hoje (dentro da cota do runbook), travadas com link, convites com data

## Para você terminar hoje (reminder)
(Só com `retomar`. No modo links, as começadas vão na seção 3 do email.)
Link do navegador: http://localhost:9323 (abas já preenchidas até a trava)
| Aba | Score | Empresa | Vaga | Já feito | Falta você | Prazo | Link da vaga |
Primeiro os convites com prazo, depois as candidaturas por score. Máximo 6. Abaixo, uma linha com
quantas outras continuam na fila (`funil.py --pendentes`).

## Enviadas hoje pela retomada
as que se resolveram com `RESPOSTAS-CONFIRMADAS.md`, já como `applied`

## Convites e etapas abertas (prioridade máxima)
Todo teste, vídeo, entrevista assíncrona, chat de triagem ou perfil comportamental ainda não feito,
com prazo e link. Vem antes de qualquer vaga nova: na prática, convite não feito costuma encerrar a candidatura.

## Fila parada (top 10 de `funil.py --pendentes`)
score, empresa, o que falta. Marcar as que se resolvem com `RESPOSTAS-CONFIRMADAS.md`.

## Follow-up e contato (top 5 de `funil.py --followup`)
enviadas com score alto há 10 a 30 dias sem retorno: sugerir mensagem ao recrutador (rascunho, o candidato envia).

## Pendências do candidato
- rascunhos `drafted` para anexar e enviar, pendências de `python3 scripts/funil.py --pendentes` ainda abertas, logins/perguntas travadas

## Próximo passo sugerido
1 a 3 itens, em ordem de impacto (convite/etapa aberta > fila parada de score alto > vaga fresca de score alto > follow-up).
```

Por fim, atualizar `state.json` (`last_run`, e `last_gmail_sweep` = hoje se a fase 1 rodou).

Regras do relatório: fatos com fonte (email, linha do tracker, anúncio); score é aderência, não chance de contratação; não repetir vagas já aplicadas ou descartadas.

## Fase 4: email diário único

Um email por dia, depois da fase 3, com empregos e estágios no mesmo email, separados por seção. É um dos emails que o projeto manda ao próprio candidato, sempre só para `candidate.notify_email` (os outros: o de estágios do `/intern-apply` quando ele roda sozinho, o resumo do `linkedin-c1` quando roda e o lembrete opcional do cron `scripts/lembrete_8h.sh`). O texto do email segue `candidate.response_language`. As seções são as que `scripts/email_diario.py` gera da config: **uma por kind configurado** (título `kinds.<kind>.label`, na ordem de `kinds`), **uma de vagas rápidas** (título `email.quick_jobs_label`) e **uma por curso de estágio** (`cursos` de `config/estagios.json`); em cada: para se candidatar, começadas, para conferir, achadas pelo monitor (só título) e já enviadas. Convites abertos de tudo vêm no topo.

1. Escrever `rodadas/<hoje>/email-avisos.json` (por URL: `aviso`, `cv`, `carta`, `pretensao`, `url` quando houver link melhor, `categoria` para corrigir a seção automática, `omitir` para duplicata ou vaga já resolvida). Estágios podem ficar em `email-estagios-avisos.json`; os dois são lidos, do dia e da véspera. Conferir: link oficial em vez de agregador, duplicata de vaga já enviada ou começada, gate rebaixado, vídeo/CAPTCHA/login, prazo, e aviso velho que o candidato já respondeu (`RESPOSTAS-CONFIRMADAS.md`). Avisos curtos e só com fato do anúncio ou do tracker.
2. `python3 scripts/email_diario.py` gera `rodadas/<hoje>/email-diario.html` e o assunto (janela de 2 dias, `--dias N` muda). Conferir que o total por seção bate com o HTML e que nenhuma linha ficou com "ver tracker".
3. `send_message` para `candidate.notify_email` (nenhum outro destinatário, sem anexo, sem número de documento pessoal, endereço ou dado de cadastro), com o HTML do arquivo copiado sem mudar nada em `htmlBody` e o assunto impresso. Se `candidate.notify_email` não estiver configurado (ver "Configuração lida"), não enviar: deixar o HTML pronto e dizer no relatório.
4. `label_thread` com `P/daily_links` e, quando o email inclui estágios, `I/internship_links` (ids do mapa em memória; criar o marcador de estágio com `create_label` se faltar, a raiz `I` antes). Conferir com `get_message` (FULL_CONTENT) que chegou na caixa de entrada com os marcadores e que os destinos batem com o arquivo: os links podem chegar reescritos como redirecionamento do Google (`google.com/url`); por isso comparar o destino final de cada um, não o texto cru do link.
5. Só depois: `python3 scripts/email_diario.py --marcar`. Se o email de hoje já saiu, não mandar outro sem o candidato pedir.
6. "Enviei a <empresa>": se a vaga já tem linha no tracker, `python3 scripts/batalhao.py atualizar diario "<url>" applied "enviada pelo candidato"`; se não tem, linha nova com `python3 scripts/batalhao.py record diario "<Empresa>" "<Cargo>" "<url>" applied "<CV usado>" "<data>: enviada pelo candidato"`. Sem Gmail: deixar o HTML pronto e dizer no relatório.

## Hook opcional de convites (exemplo documentado)

O repositório não traz nenhum hook em `.claude/settings.json` (hook roda sozinho ao abrir a sessão e é vetado pelo `tools/security_guards.py`). Quem quiser o aviso de convites atrasados na abertura de cada sessão acrescenta, **na própria máquina**, em `.claude/settings.local.json` (arquivo local, fora do versionamento):

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/scripts/convites.py\" --hook"
          }
        ]
      }
    ]
  }
}
```

`scripts/convites.py --hook` imprime JSON no formato do hook SessionStart com a lista de convites abertos e atrasados (fonte: `diario/convites.json`, mantido por esta skill).
