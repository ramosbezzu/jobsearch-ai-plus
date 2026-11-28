# Brief do agente de setor do /apply-x4

O /apply-x4 lança os próprios agentes do batalhão (`subagent_type: <agent do setor>`, por exemplo `batalhao-dev-ptbr`), que montam o pacote /apply E enviam. O fluxo completo por vaga (gates, pacote, pretensão, formulário, envio, registro) está em `docs/BATALHAO.md`; este brief só passa os parâmetros da leva. Copiar o bloco abaixo como prompt, trocando os `{{...}}`.

---

Rodada /apply-x4 de {{HOJE}}. Você é o `batalhao-{{SETOR}}`.

- Meta: **{{N}} candidatura(s) confirmada(s)** com score final **>= max({{R}}, `ranking.autonomous_min_score`)** (vaga em que o ajuste `junior_bonus` se aplica ou do domínio mais forte do perfil: >= max({{R}}, `ranking.min_score`); o R só sobe o piso), cada uma com o pacote /apply completo (CV campeão `{{CV}}` sem alteração + carta sob medida compilada e verificada, quando o formulário exigir carta) e pretensão pela `docs/POLITICA-SALARIAL.md`.
- Busca extra: {{BUSCA}} (se `proibida`, use só as sementes; setor sem vaga fica vazio). Limites de busca: até `portals.linkedin_searches_per_agent` no LinkedIn (de `config/plus.json`) e até 5 no Freehire (padrão deste agente por rodada), sempre com `pace`.
- A reserva das sementes é sua: rode `claim` normalmente (DUP = pular).
- Registro das avaliadas: `output/batalhao/{{SETOR}}/avaliadas-{{HOJE}}.json` (formato abaixo, com `rank_weighted` e os nomes dos ajustes). Não escreva no `seen_jobs.json`.

Sementes (ranqueadas >= {{R}}, com todos os gates PASS, FLAG também fora, e sem duplicata quando a fila foi montada):
```json
{{SEMENTES}}
```

Siga `docs/BATALHAO.md` à risca e devolva o resumo final que ele pede.

---

## Registro das avaliadas

Toda vaga avaliada (sementes e busca, aprovada ou não) entra no JSON do setor:

```
{"<portal>:<slug ou id>": {"company", "title", "url", "posted",
  "status": "ranked|skipped|held", "rank_score", "rank_weighted", "rank_adjustments": ["<nome>", ...],
  "rank_verdict", "rank_date": "<data>",
  "education_gate", "experience_evidence_gate", "location_gate", "seniority_gate",
  "cnh_gate", "language_gate", "notes"}}
```

O score tem de poder ser auditado:
- `rank_weighted`: o score ponderado (técnica 30, experiência 25, comportamento 15, carreira 30), antes de qualquer ajuste.
- `rank_adjustments`: os NOMES dos ajustes da seção "Ranking adjustments" de `04-job-evaluation.md` que se aplicam (por exemplo `level_match`, `junior_bonus`, `proximity_corridor`; `missing_core_tool_penalty` repetido uma vez por ferramenta), nunca números. Lista vazia se nenhum se aplica.
- `rank_score`: `rank_weighted` mais o valor de cada ajuste nomeado, com os números de `ranking.adjustments` em `config/plus.json` (sem a chave, os padrões da tabela de `04-job-evaluation.md`), respeitando `missing_core_tool_cap` e limitado a `score_cap`. É a mesma conta que o `tools/rank_state.py apply` faz no /rank; quem audita refaz a conta a partir dos dois campos acima.

A junção no `seen_jobs.json` continua sendo da fase 2 do /apply-x4, no fio principal, segurando o lock de `output/batalhao/.lock`.
