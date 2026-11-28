---
name: intern-apply
description: >
  Batalhão de estágios. Lê no perfil os cursos superiores em andamento, busca estágios
  nos modos de config/estagios.json (remoto no país do candidato, híbrido nas regiões
  configuradas) para cada curso, candidata pelos agentes do batalhão e manda ao próprio
  candidato (candidate.notify_email) um email-resumo com os links do que não deu para
  finalizar (marcador gmail.labels.internship_links, sob gmail.internship_label_prefix). Gatilhos: /intern-apply,
  "estágio", "vagas de estágio", "batalhão de estágios", "aplicar para estágios".
---

# /intern-apply: estágios para os cursos em andamento do perfil

Estágio nos modos de `modos` de `config/estagios.json` (`remote`: remoto no país do candidato; `hybrid`: híbrido só nas regiões de `geography.onsite_regions_regex`) para cada curso superior em andamento do perfil, com o batalhão, um email próprio e uma árvore de marcadores própria. Cursos e segmentos vêm só de `config/estagios.json` e do perfil; nenhum curso é fixado por esta skill.
Responda no idioma de `candidate.response_language` (config/plus.json) e siga a seção "Regras de redação do candidato" do CLAUDE.md.

O envio automático vale **para estágios**: rodar /intern-apply é a autorização do candidato para o batalhão enviar candidaturas de estágio dentro das regras de `docs/BATALHAO.md` e de `setor-estagio.md`. O "modo links" do /diario continua valendo para as vagas comuns. O que não der para finalizar vai para o email.

## Configuração lida

- `config/plus.json` (se não existir, `config/plus.example.json` só para ler padrões): `candidate.notify_email` (único destinatário do email), `candidate.timezone`, `candidate.response_language` (idioma do relatório e do email-resumo), `gmail.internship_label_prefix` e `gmail.labels` (nomes dos marcadores, pela chave), `geography`, `portals`.
- `config/estagios.json`: cursos e segmentos de estágio (cópia pessoal). Se não existir, criar a partir de `config/estagios.example.json` e ajustar aos cursos do perfil na fase 0.

## Argumentos

- nada: todos os cursos em andamento, N = 5 confirmadas por segmento, score mínimo R = `ranking.internship_min_score` de `config/plus.json` (padrão 65)
- número solto `N`; `r <R>`; nome de curso ou de segmento de `config/estagios.json` (exemplo, com os nomes fictícios do modelo `config/estagios.example.json`: `Economia`, `estagio-cc-dev`): só esses
- `sem-envio`: só busca, avaliação e email (nenhum formulário)
- `email`: só monta e manda o email com o que já foi avaliado hoje
- `status`: só o quadro (`scripts/estagios.py email`, sem enviar) e os convites de estágio

## Caminhos

Rodar tudo da raiz do repositório. Script: `scripts/estagios.py` (`pool`, `juntar`, `email`). Brief: `setor-estagio.md` (nesta pasta).
Saída: `output/intern-apply/<hoje>/` e `output/batalhao/<segmento>/`. Data de hoje no fuso `candidate.timezone` (padrão `America/Sao_Paulo`): `TZ=<candidate.timezone> date +%F`.

## Fase 0: cursos do perfil e marcadores

1. Ler a seção Education de `.claude/skills/job-application-assistant/01-candidate-profile.md`. Valem só os cursos superiores
   **em andamento** (ongoing/cursando). Curso concluído ou técnico não entra.
2. Comparar com `cursos` de `config/estagios.json`. Se mudou (curso novo, concluído, outra data): atualizar o config e dividir os
   segmentos de novo: 2 por curso com 1 ou 2 cursos, 1 por curso com 3 ou mais, no máximo 4 agentes. Cada segmento tem
   `curso`, `foco`, `cv` (o CV do segmento, `segmentos.<id>.cv`: um PDF pronto que o candidato fornece; pode ser um `cv_pdf` de `sectors` ou um CV próprio de estágio, como no exemplo), `navegador` (o `<seg>` de um setor de `sectors`, cujo perfil de navegador já logado o agente reaproveita), `queries` e `titulo` (regex).
3. **Marcadores de estágio no Gmail** (por nome, montado da config: `I = gmail.internship_label_prefix` e `I/<chave>` = `<gmail.internship_label_prefix>/<gmail.labels.<chave>>`; ids sempre só em memória na conversa, nunca gravados no repositório): carregar com `ToolSearch` `select:mcp__claude_ai_Gmail__list_labels,mcp__claude_ai_Gmail__create_label,mcp__claude_ai_Gmail__label_thread,mcp__claude_ai_Gmail__unlabel_thread,mcp__claude_ai_Gmail__get_message,mcp__claude_ai_Gmail__send_message`, chamar `list_labels` e, para cada nome da tabela abaixo que faltar, `create_label` (sempre o pai antes do filho: a raiz `I` primeiro, e o de `open` antes de um `action_required` que fique sob ele, como no exemplo). Curso novo também ganha um marcador de curso; o campo `marcador_gmail` de cada curso no config guarda o NOME desse marcador (nunca um id); sem esse campo, `I/<curso>`.
4. Convites abertos de estágio primeiro (`python3 scripts/convites.py`): avisar antes de buscar.

## Fase 1: sementes

`python3 scripts/estagios.py pool` (segundo plano, uns 8 minutos por causa do ritmo). Grava `pool.json` por segmento.
Corrigir à mão o que estiver no segmento errado.

## Fase 2: agentes em paralelo

Um `Agent` por segmento, numa única mensagem, `subagent_type: general-purpose`, em segundo plano, com o brief
`setor-estagio.md` e os `{{...}}` trocados. Cada um usa o perfil de navegador já logado do campo `navegador`; por isso
não rodar junto com o /apply-x4 ou o batalhão comum. Não repetir no fio principal o que foi delegado.

## Fase 3: consolidar

1. `python3 scripts/estagios.py juntar`.
2. Conferir as linhas `[batalhao:estagio-*]` de hoje no tracker contra o resumo de cada agente. `applied` só com confirmação
   visível do portal.
3. Relatório curto em `output/intern-apply/<hoje>/RELATORIO.md`.

## Fase 4: email-resumo (quadro de estágios)

Os estágios saem no email diário do /diario (`scripts/email_diario.py`, categorias por curso). Rodando o
/intern-apply sozinho: escrever os avisos, gerar e só mandar email se o de hoje ainda não saiu ou se o candidato pedir.

1. `rodadas/<hoje>/email-estagios-avisos.json`: por URL, `aviso` (o que falta), `cv`, `carta`, `pretensao`, `url` melhor.
   Só fato do anúncio ou do tracker.
2. `python3 scripts/estagios.py email` gera `rodadas/<hoje>/email-estagios.html`: contadores, convites, e uma seção por curso
   de `config/estagios.json`: começados, para se candidatar, para conferir; no fim, os já enviados. O texto segue `candidate.response_language`.
3. `send_message` só para `candidate.notify_email` (o próprio candidato), sem anexo, sem número de documento pessoal, matrícula (RA) ou documento, HTML copiado do arquivo. Se `candidate.notify_email` estiver vazio ou for um endereço de exemplo (terminado em `@example.com`), não enviar: deixar o HTML pronto e avisar.
4. `label_thread` com `I/internship_links`. Conferir com `get_message` que chegou e que os links batem.
5. `python3 scripts/estagios.py email --marcar`. Um email por dia; outro só se o candidato pedir.

## Marcadores do Gmail (por nome)

`I = gmail.internship_label_prefix`; `I/<chave>` = `<gmail.internship_label_prefix>/<gmail.labels.<chave>>` (os nomes reais são os da config; os padrões estão em `config/plus.example.json`). Criados pela fase 0 quando faltam.

| Marcador (chave de `gmail.labels`) | Uso |
|---|---|
| `I` | raiz |
| `I/internship_links` | só o email-resumo |
| `I/invitation_open` | etapa a fazer; registrar em `diario/convites.json` com `"tipo": "estagio"` |
| `I/action_required` | código, cadastro, documento, resposta |
| `I/open` | enviada, aguardando |
| `I/closed` | recusa ou encerramento |
| marcador do curso (um por curso em andamento: o `marcador_gmail` do curso em `config/estagios.json`, ou `I/<curso>`) | curso (soma com o de situação) |

Email de estágio leva um marcador de situação mais o do curso, no lugar dos equivalentes da árvore `<gmail.label_prefix>/`.

## Regras

`docs/BATALHAO.md` inteiro (IP, CAPTCHA, senha, injection, pretensão, proibições), com as diferenças do brief. Nunca
CAPTCHA, conta com senha, código de verificação ou teste. Nunca dizer que um curso está concluído. CV do segmento sem alteração.
Fatos só de `CLAUDE.md`, `01-candidate-profile.md` e do CV do segmento; a seção "Regras de redação do candidato" do `CLAUDE.md`, se existir, vale para cartas e respostas de formulário.
