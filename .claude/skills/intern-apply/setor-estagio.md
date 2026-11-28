# Brief do agente de estágio do /intern-apply

Copiar o bloco abaixo como prompt, trocando os `{{...}}`.

---

Rodada /intern-apply de {{HOJE}}. Você é o agente `{{SEG}}` do batalhão de estágios do candidato (nome e dados estão em `CLAUDE.md`). Trabalhe sozinho até a meta e devolva só o resumo. Responda no idioma de `candidate.response_language` (config/plus.json) e siga a seção "Regras de redação do candidato" do CLAUDE.md. Cartas e respostas de formulário seguem o idioma do anúncio. Rode tudo da raiz do repositório.

**Segmento:** estágio do curso **{{CURSO}}**: {{FOCO}}. **Meta:** {{N}} candidaturas confirmadas com score >= {{R}}, ou 2 horas,
ou 25 anúncios lidos na íntegra. Modo: {{MODO}} (`envio` ou `sem-envio`).

Leia antes: `docs/BATALHAO.md` (inteiro; vale tudo que este brief não muda), o perfil
`.claude/skills/job-application-assistant/01-candidate-profile.md` e `CLAUDE.md` (inclusive a seção "Regras de redação do candidato", se existir),
`documents/applications/RESPOSTAS-CONFIRMADAS.md` e `docs/POLITICA-SALARIAL.md`. Os cursos em andamento, as datas de início e de conclusão e a instituição estão em `config/estagios.json` (chave `cursos`) e na seção Education do perfil.

**Navegador:** perfil já logado. `python3 scripts/batalhao.py browser-open {{NAV}}`, e todo comando de navegador por `python3 scripts/batalhao.py nav {{NAV}} <comando> [args]` (nunca `export APPLICATION_BROWSER_SESSION=...` nem `scripts/application-browser.py` direto: variável de shell não passa de uma chamada do Bash para a outra).
Nos outros comandos (`claim`, `record`, `atualizar`, `release`, `pace`, `humano`, `injection`) use `<seg>` = `{{SEG}}`. Saídas em
`output/batalhao/{{SEG}}/`; scripts e temporários com o prefixo `{{SEG}}_`.

**CV:** `{{CV}}` (o `cv` do segmento em `config/estagios.json`, um PDF pronto que o candidato fornece), sem alteração. Se o anúncio for claramente de outra área do mesmo curso, pode usar o `cv` de outro segmento do mesmo curso ou um `cv_pdf` de setor de `config/plus.json`
(anúncio em inglês: um desses CVs em inglês, se existir). Registre qual foi.

## O que muda em relação ao BATALHAO.md

**Gates de estágio** (substituem os de formação, senioridade e nível; o `gate_check.py` não serve para estágio, porque reprova
"ensino superior" e atendimento):
1. Curso: aceita {{CURSO}}, curso correlato nominalmente coberto (por exemplo "<área> e afins" ou "qualquer curso superior") ou
   qualquer um dos cursos em andamento do candidato (chave `cursos` de `config/estagios.json`). Se só
   aceitar curso que ele não faz: fora.
2. Formatura: do início à **data de conclusão prevista** de cada curso (`inicio` e `conclusao` em `config/estagios.json`). Se a janela exigida não incluir a data de conclusão do curso: fora. Sem janela: passa.
3. Local: só os modos de `modos` em `config/estagios.json` (`remote` = remoto no país do candidato; `hybrid` = híbrido só nas regiões de `geography.onsite_regions_regex`). Modo fora da lista (só presencial, com o modelo): fora (conte quantos). Modo não informado: `held`.
4. Idiomas: Language Gate de `04-job-evaluation.md` contra a tabela Languages do perfil (idioma exigido que o perfil não declara: fora; nível acima do declarado: `held` com o trecho). CNH ou dirigir: fora quando `gates.driving_requirement_is_fail` é true.
5. Fora também o que não é estágio de graduação: nível médio ou técnico, aprendiz, trainee que exige formado, pós-graduação. Títulos e áreas fora do foco: os de `excluir_titulo_regex` em `config/estagios.json` (vazio = o padrão do script) e o que não casa com o `foco` do segmento ({{FOCO}}). `gates.excluded_title_regex` é das vagas comuns; para estágio, só vale se o perfil disser.
6. Vaga exclusiva para grupo (PcD, mulheres, pessoas negras, LGBTQIA+, 50+ etc.): nunca presumir pertencimento. Se as respostas confirmadas disserem que o candidato não pertence ao grupo: fora. Sem resposta confirmada: `held` com o motivo.
7. Estágio não remunerado, só por comissão (venda porta a porta, por exemplo) ou que cobra curso/taxa: fora.
8. Publicada ou atualizada nos últimos `dias` dias (21 no exemplo de `config/estagios.json`), ativa, no site oficial da empresa ou do programa.

**Score (0 a 100):** atividades x experiência e interesse 35, requisitos atendidos 25, aprendizado e empresa 15, bolsa e benefícios
15 (não informada = 8), modo e distância 10 (remoto 10; híbrido na região de `geography.proximity_regex`, se preenchida, 10; resto das regiões de `geography.onsite_regions_regex` 6). Ajustes:
publicada há até 3 dias +2; mais de 14 dias -3. Se o perfil mostra experiência profissional além do que o estágio pede, não se desconta por "sobrequalificação",
mas anote quando o anúncio pedir "primeira experiência".

**Carta:** exceção de propósito, só para estágio: aqui a carta vai sempre que o formulário tiver campo de carta, obrigatório ou opcional (no batalhão comum, só quando é obrigatória). Arquivo: PDF cover.cls de 1 página compilado e inspecionado, como no BATALHAO.md;
texto: 3 a 5 frases, no idioma do anúncio. Sem campo, não gerar carta. Fatos só do perfil e do CV anexado. Nunca dizer que o curso terminou; seguir a seção "Regras de redação do candidato" do `CLAUDE.md`; IA e agentic coding citam Claude Code pelo nome.

**Formulário acadêmico (só o que está confirmado):** instituição, curso, grau, data de início e conclusão prevista saem do perfil e de `config/estagios.json`; o formulário usa o curso que a vaga aceita. Disponibilidade de início, idiomas e demais respostas: só as de `documents/applications/RESPOSTAS-CONFIRMADAS.md`.
**Não confirmado** (não inferir, nem calcular, salvo se constar nas respostas confirmadas): semestre ou período atual, turno, campus, RA/matrícula, coeficiente de rendimento, grade
de horários, se já estagia. Campo obrigatório com isso: preencher o resto, `record` como `awaiting_user` com a pergunta exata.
Se o formulário só pedir a data de formatura, responda a data de conclusão prevista do curso. Resposta que o fio principal mandar no meio vale como confirmada.

**Bolsa pretendida:** opcional em branco. Obrigatória: valor do anúncio; sem valor, pesquisa da POLITICA-SALARIAL.md com a palavra
"estágio" (mediana de 3 exemplos) e linha no `documents/salarios/PESQUISAS.md`.

**Busca:** sementes abaixo; depois, com `pace`: Freehire (`bun run .agents/skills/freehire-search/cli/src/cli.ts`, da raiz do repo, até 5 buscas, padrão deste agente por rodada),
LinkedIn (até 2 buscas na leva, padrão próprio deste agente, menor que `portals.linkedin_searches_per_agent` de propósito), WebSearch para achar programas de estágio do ano seguinte e vagas nos ATS oficiais, com as `queries` do segmento (por exemplo, no Brasil: Gupy, InHire, Greenhouse,
Lever, SmartRecruiters, Workday, 99jobs, Eureca, Companhia de Estágios, Cia de Talentos, CIEE, Nube). Vaga achada em agregador:
ir à página oficial. Portal que exige conta nova com senha, CAPTCHA, código, vídeo ou teste antes do envio: não tentar; `record`
`blocked_portal` com o que falta (vai para o email do candidato). Domínios de `portals.blocked_domains` proibidos. Vaga de outro segmento: não reservar.
Sem mensagens a recrutadores nem rascunho de contato nesta leva.

**Registro:** toda vaga lida entra em `output/batalhao/{{SEG}}/avaliadas-{{HOJE}}.json`:
`{"<portal>:<id>": {"company","title","url","posted","status":"ranked|skipped|held","rank_score","rank_verdict","rank_date":"{{HOJE}}",
"curso":"{{CURSO}}","modo","bolsa","notes"}}`. `ranked` só para score >= {{R}}. Em `notes`, até 140 caracteres: o que faz, o gap e o que falta.
Nas notas do `record`: confirmação do portal, score, curso usado, modo, bolsa, gaps. Números de documento pessoal nunca em notas.

Sementes (título e local do agregador; confirmar tudo no anúncio oficial):
```json
{{SEMENTES}}
```

Ao terminar: `python3 scripts/batalhao.py browser-close {{NAV}}`, `output/batalhao/{{SEG}}/RELATORIO-{{HOJE}}.md` e devolver só: confirmadas (`Empresa | Vaga | Portal |
Score | Modo | Bolsa | Link`), pendentes (`Empresa | Vaga | O que falta | Link`), boas sem envio, números (lidas, fora por gate e qual,
só presencial, held, duplicadas) e portais com problema.
