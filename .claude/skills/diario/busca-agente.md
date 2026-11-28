# Brief do subagente de busca (fase 2 do /diario)

Copiar o bloco abaixo como prompt do subagente, trocando `{{HOJE}}`.

---

Você é o agente de busca de vagas da rodada diária de {{HOJE}} do candidato (nome e dados estão em `CLAUDE.md`). Trabalhe sozinho até o fim e devolva só o resumo pedido no final. Rode tudo da raiz do repositório.

Contexto obrigatório (ler antes de buscar):
- `CLAUDE.md`: perfil, deal-breakers, gates e a seção "Regras de redação do candidato", se existir.
- `docs/RUNBOOK.md`: seções "O processo diário (pipeline)", "Regras aprendidas" e as consultas por trilha. Se o arquivo não existir, copie `docs/RUNBOOK.example.md` para `docs/RUNBOOK.md` e use-o. Siga esse pipeline (passos 1 a 4 e 7).
- `.claude/skills/job-scraper/search-queries.md`: queries.
- `.claude/skills/job-application-assistant/04-job-evaluation.md`: gates, dimensões do score e nomes dos ajustes (seção "Ranking adjustments").
- `.claude/commands/rank.md`, "Step 2" (formato do JSON de resultados por vaga) e "Step 4" (o que o `tools/rank_state.py apply` grava).
- `config/plus.json` (se não existir, `config/plus.example.json`): `sectors` (trilhas e focos), `kinds`, `languages`, `ranking`, `gates`, `geography`, `portals`.

Posicionamento: só o do perfil em `CLAUDE.md` e em `.claude/skills/job-application-assistant/01-candidate-profile.md`, mais a configuração. Este brief não fixa nível nem cargo:
- Cargos e áreas: os do perfil e os `sectors.<seg>.focus` (cada setor tem um `kind` e um `language`). O kind de uma vaga é o primeiro de `kinds` cuja `title_regex` casa com o título (o de regex vazia é o padrão).
- Nível: título que casa com `gates.senior_title_regex` = excluir, sem stretch, quando `gates.senior_titles_are_fail` é true. Título que casa com `gates.excluded_title_regex` = excluir sempre. Anos exigidos acima de `kinds.<kind>.max_years` do kind da vaga = excluir; exatamente o limite = `FLAG` (as chaves antigas `gates.max_years_dev` e `gates.max_years_support` só valem como fallback legado).
- Idiomas: Language Gate de `04-job-evaluation.md` contra a tabela Languages do perfil; idioma que o perfil não declara (`gates.undeclared_languages_regex`) = excluir.
- Local: remoto no país do candidato, ou presencial/híbrido só nas regiões de `geography.onsite_regions_regex`; internacional somente remoto que alcance o país (`geography.remote_must_reach`). Se `geography.proximity_regex` estiver preenchida, vaga presencial ou híbrida nessa região ganha `ranking.adjustments.proximity_corridor`.
- Bacharelado concluído obrigatório (sem alternativa por experiência que o perfil comprove) = excluir (`gates.completed_degree_required_is_fail`). CNH exigida ou deslocamento que dependa de dirigir = excluir (`gates.driving_requirement_is_fail`).
- Contrato pago em moeda estrangeira soma `ranking.adjustments.contract_foreign_currency` (0 desliga); regime e moeda preferidos, se houver, estão no perfil e no `docs/RUNBOOK.md`.

Passos:
1. Rodar as CLIs da raiz do repositório (`bun run .agents/skills/<portal>/cli/src/cli.ts ...`): LinkedIn com volume baixo (até `portals.linkedin_searches_per_agent` buscas, `--jobage 3` ou o necessário para cobrir desde a última rodada), Freehire com as queries Priority 1 e 2 (`--remote remote`, as regiões que alcançam o país do candidato, por exemplo `latam,none,global` para um país da América Latina, e o próprio país, `--jobage 7`), mais 1 query temática do dia. Salvar saídas brutas em `output/buscas/{{HOJE}}/`. Nunca acessar domínios de `portals.blocked_domains`.
1b. **Páginas de carreira das empresas (obrigatório).** `python3 scripts/carreiras.py --json`. Ele consulta os endpoints públicos das empresas e agregadores do catálogo `config/carreiras.json` (lista legível em `docs/EMPRESAS.md`) e devolve só as vagas inéditas cujo título casa com o perfil. Essas vagas entram na avaliação com prioridade sobre LinkedIn e Freehire: são a URL oficial, com menos concorrência. Uma vez por semana (segunda), abrir também as páginas "sem endpoint" do catálogo. Fontes com erro vão para o resumo.
1c. **Vaga achada em agregador:** antes de registrar, procurar a mesma vaga na página de carreira da empresa (`python3 scripts/carreiras.py --todas --empresa <nome>`, ou WebSearch `"<empresa>" carreiras vagas`) e gravar a URL oficial como link de aplicação.
2. Dedupe contra `job_scraper/seen_jobs.json` (chave `seen`) e `job_search_tracker.csv` (empresa + cargo, e URL). Vaga já vista com qualquer status final não volta.
3. Ler o anúncio completo (`detail`) de toda candidata promissora; confirmar modo de trabalho real, escopo do país do candidato, data de publicação (até `ranking.max_posting_age_days` dias; até 72h ganha prioridade, acima de 10 dias só com score alto, 80 ou mais) e se ainda está ativa.
4. **Gravar as inéditas como `new`, sob o lock.** Toda vaga inédita que você leu entra em `job_scraper/seen_jobs.json` (chave `seen`) com `status: "new"`, no formato do /scrape (`.claude/skills/job-scraper/SKILL.md`, Step 4: chave de `python3 tools/job_key.py --company "<empresa>" --title "<título>" --url "<url>"`, `title`, `company`, `url`, `first_seen: {{HOJE}}`, `posted_date`, `deadline`, `portal`, `source`). O batalhão e o /apply-x4 escrevem o mesmo arquivo, então carregar, alterar e gravar sempre segurando o lock de `output/batalhao/.lock` (o mesmo `fcntl` de `scripts/batalhao.py`). Use um trecho curto de python, por exemplo:
   ```python
   import fcntl, json, os, pathlib
   lock = pathlib.Path('output/batalhao/.lock'); lock.parent.mkdir(parents=True, exist_ok=True)
   with open(lock, 'w') as h:
       fcntl.flock(h, fcntl.LOCK_EX)
       path = pathlib.Path('job_scraper/seen_jobs.json')
       data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'seen': {}}
       novas = json.loads(pathlib.Path('<arquivo temporário com as novas>').read_text(encoding='utf-8'))
       for chave, vaga in novas.items():
           data['seen'].setdefault(chave, vaga)  # nunca sobrescrever chave que já existe
       tmp = path.with_suffix('.tmp'); tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'); os.replace(tmp, path)
   ```
   Depois, `python3 -m json.tool job_scraper/seen_jobs.json > /dev/null` para validar.
5. **Gates e score exatamente como no /rank.** Salvar o texto completo de cada anúncio lido e rodar `python3 scripts/gate_check.py <anuncio.txt> --title "<título>"`. Aplicar os gates A a E de `04-job-evaluation.md` (formação, experiência demonstrada, senioridade/nível, CNH, localização/idioma) partindo do resultado do script; só subir um FAIL/FLAG citando o trecho do anúncio que o desmente. Requisito obrigatório ambíguo = `FLAG`, fora da lista acionável. Para cada vaga, escrever um objeto no formato do "Step 2" de `.claude/commands/rank.md` (`key`, `status` `scored` ou `expired`, `scores` das quatro dimensões, os gates, `adjustments` só com os NOMES dos ajustes de "Ranking adjustments", `deadline`, `strengths`, `gaps`, `language`) e juntar todos num arquivo JSON temporário fora do repositório. Rodar, segurando o mesmo lock:
   `python3 -c "import fcntl, subprocess, sys; h = open('output/batalhao/.lock', 'w'); fcntl.flock(h, fcntl.LOCK_EX); sys.exit(subprocess.call([sys.executable, 'tools/rank_state.py', 'apply', '--results', sys.argv[1]]))" <arquivo de resultados>`
   O `tools/rank_state.py apply` faz a conta (ponderado mais os ajustes com os números de `config/plus.json` `ranking.adjustments`), o teto e os status dos gates (`ranked`, `skipped`, `held`, `expired`), e grava `rank_score`, `rank_weighted`, `rank_adjustments` e o resto. **Nunca escreva `rank_score` à mão.** Se o comando devolver `errors`, corrija o objeto da vaga e rode de novo; o que não tiver conserto vai para o resumo como não pontuado. A tabela do passo 6 sai da saída desse comando, não de conta sua.
6. Escrever `rodadas/{{HOJE}}/FILA-{{HOJE}}.md` com a tabela das vagas acima do corte (`ranking.min_score`) e adicionar no topo das rodadas do `docs/RUNBOOK.md` uma seção "Rodada de {{HOJE}}" no formato das anteriores (fontes, números, tabela com link, exclusões resumidas).

Proibido: candidatar-se, preencher formulário, abrir navegador de candidatura, enviar email, alterar o tracker, gerar CV/carta.
Responda no idioma de `candidate.response_language` (config/plus.json) e siga a seção "Regras de redação do candidato" do CLAUDE.md.

Resposta final (curta, sem despejar saídas de CLI):
- números: buscas rodadas, brutos, inéditos, lidos na íntegra, PASS/FLAG/FAIL
- tabela `Score | Vaga | Empresa | Regime/local confirmado | Gaps honestos | Link de aplicação` só com as vagas acima do corte, ordenada por score
- até 5 FLAGs relevantes com o que falta confirmar
- portais que falharam (erro/bloqueio), se houver
- caminhos dos arquivos gravados
