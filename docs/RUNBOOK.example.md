# RUNBOOK (modelo)

Runbook da caça diária de vagas. Copie este arquivo para `docs/RUNBOOK.md` (a cópia pessoal não é versionada) e preencha. O /diario, o agente de busca e o agente de vagas rápidas leem a cópia pessoal; o agente de busca acrescenta no topo, a cada rodada, a seção "Rodada de AAAA-MM-DD".

Este modelo é só estrutura: os valores abaixo são exemplos fictícios. Nada aqui é regra do repositório; as regras de verdade moram em `CLAUDE.md`, em `config/plus.json` e em `.claude/skills/job-application-assistant/04-job-evaluation.md`.

## Objetivo e foco atual

- Objetivo: <o tipo de vaga, o modo de trabalho e o regime que você busca, em uma frase>.
- Trilhas ativas (uma por setor de `config/plus.json`): <os setores da sua config; na configuração de exemplo, dev-ptbr, dev-en, suporte-ptbr e support-en>.
- Piso salarial preferencial, se houver: <valor e moeda>. Salário não publicado não é presumido: fica como `confirmar na triagem`.
- Foco temporário (data e motivo), se houver: <cargo ou área incluída ou excluída por um tempo, com a data de fim>.

## Como disparar a rodada

Diga ao Claude: "rodada de hoje" ou rode `/diario`. O Claude executa o pipeline abaixo sem perguntar de novo.

## O processo diário (pipeline)

1. **Scrape** (CLIs em `.agents/skills/`, rodar da raiz do repositório):
   - Páginas de carreira primeiro: `python3 scripts/carreiras.py --json` (catálogo em `config/carreiras.json`).
   - LinkedIn, volume baixo (no máximo `portals.linkedin_searches_per_agent` buscas, de `config/plus.json`):
     `bun run .agents/skills/linkedin-search/cli/src/cli.ts search -q "<cargo e tecnologia>" -l "<país ou região>" --remote remote --jobage 7 --format json`
   - Freehire, aguenta mais volume:
     `bun run .agents/skills/freehire-search/cli/src/cli.ts search -q "<termos>" --remote remote --region <regiões que alcançam seu país, ex.: latam,none,global> --jobage 14 --limit 25`
     `bun run .agents/skills/freehire-search/cli/src/cli.ts search -q "<termos>" --remote remote --country <PAÍS> --jobage 14 --limit 25`
   - Variar 1 query temática por dia (<ex.: um segmento de mercado diferente por dia>).
   - Queries completas em `.claude/skills/job-scraper/search-queries.md`.
2. **Dedupe**: descartar tudo que já existe em `job_scraper/seen_jobs.json` e em `job_search_tracker.csv`. Vaga já vista com status `skipped` ou `discarded` não volta.
3. **Verificação anti geo-spoofing (obrigatória)**: antes de rankear qualquer vaga internacional acima do corte, buscar o detalhe (`detail <id|slug>`) e confirmar no TEXTO da vaga que o modo é remoto de verdade e que o escopo alcança o país do candidato. A localização do LinkedIn às vezes não bate com o anúncio (por exemplo vaga presencial em outro país). Vaga com escopo restrito a outro país é descartada.
4. **Rank**: pontuar com `.claude/skills/job-application-assistant/04-job-evaluation.md`.
   - Ler o anúncio completo e aplicar os gates antes do score (`python3 scripts/gate_check.py`).
   - Toda exigência central e pelo menos 70% dos requisitos obrigatórios precisam ter evidência real no perfil; requisito preferencial pode ficar como gap honesto.
   - Registrar tudo em `seen_jobs.json`: as inéditas entram como `new` e a pontuação é gravada pelo `python3 tools/rank_state.py apply` (como no /rank; ver `.claude/skills/diario/busca-agente.md`), nunca com `rank_score` escrito à mão.
5. **Pacotes**: o CV é o campeão do setor (`sectors.<seg>.cv_pdf`), sem alteração; só a carta é sob medida, e só quando o formulário exige carta (verificada pelo checklist do `CLAUDE.md`). CV novo por vaga só se o candidato pedir, pelo `/apply`.
6. **Fila de pedidos** (opcional): outras ferramentas podem deixar pedidos de pacote em arquivos próprios; trate cada pedido pendente como uma vaga a empacotar.
7. **Report**: apresentar as vagas com LINK DE APLICAÇÃO sempre, score, regime (CLT, PJ, contract) e gaps honestos. Cada envio confirmado vira linha no `job_search_tracker.csv`.

## Consultas de busca por trilha

Uma subseção por setor de `config/plus.json`. Liste cargos e variações, e as consultas que mais rendem.

### Trilha: <setor 1, ex.: dev-ptbr>
- Cargos e variações: <os cargos do seu perfil para este setor, nos níveis que você busca>
- Termos de ferramentas e domínio: <as ferramentas e os domínios do seu perfil>
- Consultas que rendem: <registrar aqui o que funcionou>

### Trilha: <setor 2, ex.: suporte-ptbr>
- Cargos e variações: <...>
- Termos de ferramentas e domínio: <...>
- Consultas que rendem: <...>

## Regras aprendidas

Registre aqui, uma linha por regra, o que a experiência mostrou (com a data se ajudar). Exemplos de formato:
- <ex.: portal X devolve quase só vagas acima do meu nível; usar a página de carreira da empresa>
- <ex.: vagas repostadas por agência com id novo: conferir empresa e cargo no tracker antes de abrir>
- <ex.: localização do LinkedIn que não bate com o anúncio em vagas internacionais: sempre confirmar no texto>

## Vagas rápidas (preferências)

Lido pelo /diario e pelo agente de vagas rápidas (fase 2c). Só vale se existir um CV padrão em `cv/vagas_rapidas/`. Tudo o que define uma vaga rápida mora aqui: o que não estiver preenchido não autoriza envio automático (a vaga vai só como link). Sem esta seção preenchida, o agente não envia nada.
- Cargos e níveis, em ordem de prioridade: <...>
- Escalas aceitas e escalas fora: <...>
- Piso salarial: <valor e moeda; se quiser, um piso diferente quando o anúncio dá benefícios>
- Salário não informado no anúncio: <enviar com ressalva, ou só link>
- Modos de trabalho aceitos: <remoto, híbrido, presencial>
- Cidades, bairros ou regiões preferidos: <...>
- Janela de publicação: <dias; sem valor, 10>
- Cota por dia: <número; sem valor, 1, no máximo 2>
- Portais e remetentes de email que contam como vaga rápida (para o marcador `gmail.labels.quick_jobs`): <...>
- Cursos, certificações ou documentos que não tenho (vaga que exige = fora): <...>

## Log por rodada

Formato de cada seção (o agente de busca insere a mais nova no topo desta área):

### Rodada de AAAA-MM-DD (janela e fontes)

- Fila do dia: `rodadas/AAAA-MM-DD/FILA-AAAA-MM-DD.md` (N vagas acima do corte e N FLAGs). Saídas brutas em `output/buscas/AAAA-MM-DD/`.
- Fontes: <carreiras.py, LinkedIn (N buscas), Freehire (N buscas, tema do dia), portais>.
- Números: <brutos, únicos, inéditos após dedupe, lidos na íntegra, PASS, FLAG, FAIL>.

| Score | Vaga | Empresa | Situação | Aplicação |
|------:|------|---------|----------|-----------|
| 85 | Exemplo de cargo | Empresa Exemplo | <regime>, <modo>, gap: <o que falta> | [Aplicar](https://example.com/vaga) |

- FLAG: <vagas que dependem de confirmação, com o que falta confirmar>.
- Excluídas por gate: <resumo por motivo: diploma, anos ou nível, ferramenta central, localização, idioma, título excluído>.

(Rodadas anteriores ficam abaixo, da mais nova para a mais antiga.)
