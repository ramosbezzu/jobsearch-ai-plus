<p align="center">
  <img src="assets/mascot/pip_flight_loop.gif" alt="Pip, the courier bird" width="200">
</p>

# JobSearch AI Plus

*[Leia em português: README.pt-BR.md](README.pt-BR.md)*

A job search that runs on your machine, extended with a **parallel apply battalion**, a **daily routine** (Gmail sweep, new jobs, daily e-mail), an **internship battalion**, **eligibility gates** and **ranking adjustments**. Everything is driven by your own profile and one config file.

This project is built on [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search) (MIT) and keeps all of its commands (`/setup`, `/scrape`, `/rank`, `/apply`, `/interview`, `/outcome`, ...). The "plus" layer is Brazil-first (Portuguese prompts, Brazilian portals and ATS such as Gupy, InHire and Solides, CLT and PJ salary math), but every personal value lives in config, so it adapts to any candidate. See the [upstream README](https://github.com/MadsLorentzen/ai-job-search#readme) for the core commands in depth.

> This is an independent open-source project, not affiliated with, endorsed by or maintained by Anthropic. It runs on [Claude Code](https://claude.com/claude-code).

**Contents:** [Real case](#it-works-a-real-case) · [What you get](#what-you-get) · [Requirements](#requirements) · [Quick start](#quick-start) · [1. Configure MCP](#1-configure-mcp) · [2. Configure accounts](#2-configure-accounts) · [3. Configure the profile](#3-configure-the-profile) · [4. Configure the ranking](#4-configure-the-ranking) · [Daily use](#daily-use) · [Safety and privacy](#safety-and-privacy) · [Troubleshooting](#troubleshooting) · [Glossary](#glossary) · [Repo map](#repo-map) · [Credits](#credits-and-license)

## It works: a real case

This repo came out of a real job search, run with the repo itself, and it ended in a **job offer**. Numbers from the author's tracker (July to December 2026; almost every application went out in October and November, after the battalion was in place), computed with `scripts/funil.py`:

| Funnel stage | Result |
|---|---|
| Applications sent | **273** |
| Any response (test, interview, contact or rejection) | **77 (28%)** |
| Invitations to a next step (test, video or interview) | **35 (13%)** |
| Offer | **1: L2 application support analyst** |

How the offer happened: the `batalhao-suporte-ptbr` agent found the job on a Gupy careers page three days after it was posted, scored it 86, ran the gates, attached the champion support CV, researched the salary expectation, filled the form and stopped only at the questions that needed a human answer. The candidate confirmed and sent it. `/diario` picked up the HR interview invitation from Gmail and the invitation alarm kept it at the top of the list. From application to offer: **11 days**.

What the funnel taught us: the search was never the bottleneck, the end of the funnel was. 6 invitations were lost for lack of a timely reply, which is why `/diario` opens with pending invitations before any new application. Your results depend on your profile and your market, but volume with quality and daily follow-up are what this repo automates.

## What you get

| Layer | Commands and agents | What it does |
|---|---|---|
| Core (upstream) | `/setup` `/scrape` `/rank` `/apply` `/interview` `/outcome` `/gmail-sync` `/html-report` `/notion-sync` `/expand` `/upskill` `/add-portal` `/add-template` `/reset` | Profile, search, triage, tailored CV and cover letter (LaTeX), interview prep, tracker |
| Plus: battalion | `/apply-x4`, agents `batalhao-dev-ptbr`, `batalhao-dev-en`, `batalhao-suporte-ptbr`, `batalhao-support-en` | One agent per sector, in parallel. Each one picks jobs above your minimum score, runs the gates, attaches your champion CV, writes a cover letter only when the form requires one, researches the salary expectation, fills the form and sends. Stops on CAPTCHA, password, code, test or video and queues the job for you. |
| Plus: daily routine | `/diario` | Sweeps Gmail for replies and updates the tracker, labels threads, searches new jobs, sends **one daily e-mail to yourself** with the links, and prints a status with open invitations, stuck applications and follow-ups. |
| Plus: internships | `/intern-apply` | Same battalion idea for internships, driven by the courses in your profile. |
| Plus: extra agents | `linkedin-c1`, `batalhao-freela` | LinkedIn search for jobs that ask for a language you master (`language_search`; the name is historical), reports only and never applies; freelance and contract hunter plus sidekick of the sector agents. |
| Plus: rules | gates A to E, ranking adjustments | Hard vetoes (degree, demonstrated experience, seniority, driving licence, location, language) and score adjustments (level, contract currency, proximity, freshness, competition), all numbers in `config/plus.json`. |
| Plus: scripts | `scripts/*.py` | Claims and de-duplication across agents, per-domain pacing and block list, funnel and follow-up report, careers-page monitor, invitation alarm, CLT to PJ salary conversion, one folder per application. |

```
 /setup        /scrape + /diario vagas            /apply-x4  (or /apply for one job)
   |                    |                              |
 profile  ->   seen_jobs.json  ->  /rank  ->   gates A..E + adjustments = final score
 + config            |                              |
                     v                              v
              daily e-mail to you          sector agents in parallel (claim, pace, package,
              (links, status)              fill form, send or queue for a human)
                     ^                              |
                     +------ /diario: Gmail sweep, labels, tracker, invitations <---+
```

## Requirements

- [Claude Code](https://claude.com/claude-code) (no free tier: a Claude Pro/Max/Team plan or API credits).
- Python 3.10+ (the scripts use only the standard library) and [Bun](https://bun.sh) (portal CLIs).
- LaTeX with `lualatex` (CV) and `xelatex` (cover letter). For `/apply` alone the ATS check is optional (`pip install pypdf` or Poppler `pdftotext`); the battalion **requires** Poppler (`pdftotext` and `pdfinfo`: `apt install poppler-utils` or `brew install poppler`).
- For the battalion: **Linux, macOS or WSL2** (the scripts use `fcntl`; native Windows is not supported), Node.js (`npx`), the Playwright CLI and a Playwright Chromium. `rsync` is used to copy browser profiles when present (falls back to a plain copy).
- A Gmail account connected to Claude Code through MCP, for `/diario`, `/intern-apply` and `linkedin-c1` (the battalion itself does not need Gmail).

## Quick start

### 1. Fork and clone

```bash
gh repo fork ramosbezzu/jobsearch-ai-plus --clone
cd jobsearch-ai-plus
gh repo set-default <your-github-username>/jobsearch-ai-plus
```

> [!IMPORTANT]
> **A fork of this repo is always public**, and `/setup` writes your personal data (name, contact details, employment history, salary expectations) into **tracked** files. If this copy is for your own job search rather than for contributing changes back, use a **private repository** with this repo as `upstream` instead: the two-minute recipe is in [SETUP.md section 8](SETUP.md#8-pulling-upstream-updates-into-your-fork). The plus layer keeps its own runtime data (config, CVs, tracker, rounds, browser profiles) out of git, but `CLAUDE.md` and the skill files that `/setup` fills are tracked.

### 2. Install the tools

```bash
# portal CLIs (Bun)
for tool in linkedin-search freehire-search; do (cd .agents/skills/$tool/cli && bun install); done

# browser automation for the battalion (Playwright CLI + Chromium)
npx @playwright/cli --help          # caches the CLI under ~/.npm/_npx
npx playwright install chromium     # Chromium under ~/.cache/ms-playwright

# optional ATS check
pip install pypdf
```

The Danish portal skills that ship with upstream (`jobbank`, `jobdanmark`, `jobindex`, `jobnet`) stay in `.agents/skills/`; ignore them or add portals for your market with `/add-portal`. On macOS set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to your Chromium path (auto-discovery only knows the Linux cache layout).

### 3. Create your private config files

```bash
cp config/plus.example.json config/plus.json            # candidate, sectors, ranking, gates, geography, portals, gmail
cp config/estagios.example.json config/estagios.json    # only if you use /intern-apply
mkdir -p cv/champions documents/applications
```

Both config files are gitignored. Everything below explains what to put in them. When you are done, `python3 scripts/plus_config.py check` lists what is still missing (example data left in `candidate`, a sector without its CV or agent file, no confirmed-answers file).

### 4. Connect, log in, set up

1. [Configure MCP](#1-configure-mcp) (Gmail first).
2. [Configure accounts](#2-configure-accounts): log in to your portals once in the master browser profile.
3. [Configure the profile](#3-configure-the-profile): run `claude`, then `/setup`, then fill `config/plus.json` and add your champion CVs.
4. [Configure the ranking](#4-configure-the-ranking): gates, limits, adjustments.

### 5. First run

```text
/scrape                   # or: /diario vagas        (search new jobs)
/rank                     # score what was found
/diario status            # no Gmail, no search: just the consolidated status
/apply-x4 sem-busca r 80  # one package per sector from the ranked queue, minimum final score 80
```

Start with `/apply-x4` on a small batch and watch the first submissions. Read [Safety and privacy](#safety-and-privacy) before you let it send anything.

---

## 1. Configure MCP

The toolkit uses three kinds of tools. Only the first one is an MCP server.

| Need | Used by | How it is provided | Required? |
|---|---|---|---|
| **Gmail** (`mcp__claude_ai_Gmail__*`) | `/diario`, `/intern-apply`, `linkedin-c1`, `/gmail-sync` | the claude.ai Gmail connector | Required for those commands; the battalion and `/apply` work without it |
| **Notion** | `/notion-sync` | Notion MCP server | Optional |
| **Browser** | the sector agents | Playwright CLI driven by `scripts/application-browser.py` (not an MCP) | Required for autonomous sending |
| Web | all research steps | Claude Code's built-in `WebFetch` and `WebSearch` | Built in |

### Gmail

1. In claude.ai open **Settings, Connectors, Gmail** and connect the Google account you use for job applications (OAuth, the repo never sees a password). A dedicated address for the job search is recommended: the daily e-mail, the labels and the confirmations all live there.
2. Start Claude Code logged in to the **same claude.ai account**. The connector shows up automatically. Check with `/mcp`: Gmail must be listed as connected.
3. Smoke test: run `/diario email`. Phase 1.0 of `/diario` calls `list_labels` as the liveness test and creates the labels it needs with `create_label`. If the tools are missing it reports **"Gmail MCP: FORA"**, skips the Gmail phase and carries on; it never falls back to IMAP or another channel.
4. Labels are referred to **by name**, never by id. In the skills, `P/<key>` and `I/<key>` stand for `<gmail.label_prefix>/<gmail.labels.<key>>` and `<gmail.internship_label_prefix>/<gmail.labels.<key>>`; `/diario` builds the names from config, creates the missing ones and keeps the ids only in memory during the conversation. Every name is configurable: the prefix (`gmail.label_prefix`, default `Candidaturas`; `gmail.internship_label_prefix`, default `Estagios`) and each label under it (`gmail.labels.open`, `closed`, `paused`, `talent_pool`, `quick_jobs`, `action_required`, `invitation_open`, `invitation_lost`, `underqualified`, `stale`, `daily_links`, `internship_links`). The default tree:

   ```
   Candidaturas/Em aberto            Candidaturas/Em aberto/Exige sua acao
   Candidaturas/Encerradas           Candidaturas/Convite aberto
   Candidaturas/Pausadas             Candidaturas/Convite perdido
   Candidaturas/Banco de talentos    Candidaturas/Underqualified
   Candidaturas/Vagas rapidas        Candidaturas/Antigas sem retorno
   Candidaturas/LINKS DE VAGAS PARA SE CANDIDATAR   (the daily e-mail; internships: Estagios/LINKS DE ESTÁGIOS PARA SE CANDIDATAR)
   ```
5. Optional Gmail filters: `docs/gmail/*.example.xml`. Review them, change the label prefix inside if you changed it in config, and import via Gmail **Settings, Filters and Blocked Addresses, Import filters**. They **add** labels, star or mark invitations as important, and keep matching mail out of spam; they never archive or delete.
6. Permissions. Claude Code asks before each MCP tool call. To stop the prompts for read-only calls, add them to `.claude/settings.local.json` (gitignored; the shared `.claude/settings.json` is pinned by `tools/security_guards.py`):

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

   Leave `send_message`, `label_thread`, `create_label` and the other writes on "ask" until you trust the flow. E-mails only ever go from you to **`candidate.notify_email`** (yourself): the `/diario` daily summary, the `/intern-apply` summary, the `linkedin-c1` summary and the optional cron reminder. `/diario` also uses `mark_thread_spam`, only for obvious scams or junk. The skills never reply to, forward or e-mail a third party, and they never attach files (attachments sent through the connector corrupted PDFs in testing, so drafts carry no attachment and you attach the CV yourself).
7. Using a different Gmail MCP server? The skills name the claude.ai tool ids. Rename them in one pass, `grep -rl 'mcp__claude_ai_Gmail__' .claude | xargs sed -i 's/mcp__claude_ai_Gmail__/mcp__<your-server>__/g'`, and check that your server exposes `search_threads`, `get_thread`, `get_message`, `list_labels`, `create_label`, `label_thread`, `unlabel_thread` and `send_message`.
8. Links in the daily e-mail may arrive rewritten as Google redirects (`google.com/url`). `docs/MODELO-EMAIL.md` documents the workaround (empty `<span></span>` inside domains) that the e-mail templates use.

### Notion (optional)

```bash
claude mcp add --transport http notion https://mcp.notion.com/mcp
```

Start a **new** session (servers added mid-session are picked up on restart), run `/mcp` to finish the OAuth login, then `/notion-sync`. If Notion is not reachable the command prints one line and exits.

### Browser (not an MCP)

The sector agents drive a real Chromium through the Playwright CLI, one persistent profile per agent, always through `scripts/application-browser.py`. Setup is in [Configure accounts](#2-configure-accounts).

### Scheduling

`scripts/lembrete_8h.sh` is a cron-friendly daily reminder (see the header of the file for the crontab line). `DRY=1 scripts/lembrete_8h.sh` is a safe test: it builds the HTML and only calls `list_labels` to prove Gmail answers, with the send tool blocked. It runs Claude headless with the built-in tools limited to `Read` and `ToolSearch` (`--tools`) and only `send_message` pre-approved, and the prompt fixes the single recipient (`candidate.notify_email`; the script refuses to run with an empty or example address). It handles untrusted posting titles, so keep it that way and do not widen its tools.

---

## 2. Configure accounts

The repo never stores a password. Accounts are used in four ways.

| Account | Why | Where it lives |
|---|---|---|
| Claude (Pro/Max/Team or API) | runs everything | Claude Code login |
| GitHub | your private copy of this repo | `gh auth login` |
| Gmail (the connected one) | confirmations, replies, the daily e-mail, labels | MCP connector (see above). Use **this same address in every form**: `candidate.notify_email` in config and the e-mail answer in `documents/applications/RESPOSTAS-CONFIRMADAS.md` |
| Job portals (Gupy, LinkedIn, InHire, Solides, Greenhouse, Lever, Ashby, Workable, ...) | submit applications | cookies inside your **master browser profile**, `output/private/chromium-profile` |

### Log in once: the master browser profile

Agents never log in by themselves. You log in **once**, by hand, in a browser that uses the master profile. Each agent then gets its own **copy** of that profile (`output/private/profiles/batalhao-<seg>`), so the master is never modified and agents never share a session.

```bash
npx @playwright/cli --help && npx playwright install chromium    # once (see Quick start)

python3 scripts/application-session.py login --headed   # opens a visible Chromium on the master profile (needs a display; WSLg works)
# log in to every portal you will apply through: LinkedIn, Gupy, InHire, Solides ... solve any CAPTCHA yourself
python3 scripts/application-session.py save              # stores the session state (cookies, storage) privately
python3 scripts/application-browser.py close             # closes the browser and flushes the profile to disk
```

No display (a server, SSH)? Run `python3 scripts/application-session.py login` (headless) and then `python3 scripts/batalhao.py painel`: it prints a local URL (`http://localhost:9323`) where you can see and take over the tab to log in; finish with `application-session.py save`, `application-browser.py close` and `batalhao.py painel fechar`.

After that each agent just runs `python3 scripts/batalhao.py browser-open <seg>`, which copies the master profile on first use, and drives its own browser with `python3 scripts/batalhao.py nav <seg> <command>` (goto, snapshot, fill, click, upload...). Environment variables do not survive between Claude Code's Bash calls, so agents never rely on `export`; that is what keeps them out of the master session. `python3 scripts/application-session.py status` shows whether the master profile and a saved state exist.

Agents also refuse to type contact data into a form while `candidate` in `config/plus.json` still has the example values (Alex Example, an `@example.com` e-mail or `+55 11 90000-0000`): the job goes to the human queue instead.

Notes:

- Gupy keeps **one candidate profile per account**. In practice the profile fields (dated experiences, skills) and the objective tests weigh in the screening, not only the PDF, so fill that profile for the sector you apply to most.
- LinkedIn search through the public CLI needs no login. The login in the master profile is only for "Easy Apply" style submissions, at low volume: the battalion allows a few LinkedIn searches per agent (`portals.linkedin_searches_per_agent`) and paces every domain.
- Greenhouse, Lever, Ashby, Workable and most company career pages need no account. Some send an e-mail code to the Gmail above: the agent stops and queues the job for you.
- Passwords: if a human-assisted step needs one, `python3 scripts/application-browser.py secret-fill "<field label>"` reads it from the terminal (or stdin): it is never written to a file, a log, your shell history or the command you type. It is handed once to the local Playwright process, so for a moment it is visible in this machine's process list.
- Sessions expire. If an agent reports a logged-out portal, log in again as above and delete `output/private/profiles/batalhao-<seg>` so the next `browser-open` re-copies the master.

### Private data files (never committed)

| File | Purpose |
|---|---|
| `output/private/candidate-documents.json` | CPF, RG, address, only for forms that require them. Template: `config/candidate-documents.example.json` (all values empty on purpose). The field `cpf_use_authorized` controls use. Agents may type these numbers into a form but **never** write them to the tracker, notes, reports or any file outside `output/private/`. |
| `documents/applications/RESPOSTAS-CONFIRMADAS.md` | Confirmed answers to screening questions (contact, work authorization, PJ availability, languages, salary policy, "have you worked here before"). A question with a confirmed answer no longer blocks an application. Template: `docs/templates/RESPOSTAS-CONFIRMADAS.example.md`. |
| `config/plus.json` | your settings, see below |

### Human in the loop

The agents are told to stop, not improvise, on: CAPTCHA, video, technical test or questionnaire, e-mail or SMS code, password login, account creation with a password, a screening question without a confirmed answer, a document you have not provided. Each stop is recorded:

```bash
python3 scripts/batalhao.py humano <seg> "<Company>" "<Role>" "<url>" "<what is missing>"   # queue for you
python3 scripts/batalhao.py painel                                                        # local URL to see and take over the agents' tabs
```

The queue is `output/batalhao/SESSAO-ACOMPANHADA.md`; the tracker row gets `blocked_portal` or `awaiting_user`; `/diario` lists them under "Pendências do candidato". Possible prompt injections found in postings are logged to `output/batalhao/PROMPT-INJECTION.md` and the application is not sent.

### Blocked portals and pacing

`portals.blocked_domains` (default `indeed.com`, `catho.com.br`) are refused by `batalhao.py pace`. `portals.pace_seconds` sets the minimum gap per domain across **all** agents (default LinkedIn 60 s, Gupy 25 s, others 12 s). On a 403, 429, "verify you are human" or Cloudflare page the agent stops on that domain (`batalhao.py bloqueio`, valid for every agent) and moves on. Edit both in `config/plus.json`.

---

## 3. Configure the profile

Three layers, from "who you are" to "what the battalion needs".

### 3.1 Your profile (the core `/setup`)

```bash
claude
/setup
```

`/setup` offers three paths: read your `documents/` folder (CV PDF, LinkedIn export, diplomas, references, past applications), import one CV pasted in chat, or an interview. It fills `CLAUDE.md`, `01-candidate-profile.md`, `02-behavioral-profile.md`, the personalised parts of `04-job-evaluation.md`, `05-cv-templates.md`, `06-cover-letter-templates.md`, `07-interview-prep.md`, `cv/main_example.tex` and `.claude/skills/job-scraper/search-queries.md`. It is safe to re-run; `/setup --section search` rewrites only the queries. `/expand` enriches the profile from your public links; `/reset profile` wipes it.

What the plus layer needs from `CLAUDE.md`:

- **Languages table** (with levels). A posting that requires an undeclared language fails the language gate.
- **Positioning and deal-breakers** (target level, no driving licence, region, accepted work modes, degree in progress). The gates read these.
- **`Regras de redação do candidato`** section (new, optional): wording rules that must hold in every CV, letter and e-mail, for example how a past title is written, claims never to make (customer counts, revenue, a certificate that covers only part of a skill), how a certificate is cited, which projects are "personal projects". The skills read it before writing anything.
- Facts only. The agents may cite only what is in `CLAUDE.md`, `01-candidate-profile.md` and the champion CV. Never invent a number, a skill or years of experience. AI tooling is always cited by name: **Claude Code**.

### 3.2 `config/plus.json`: candidate, kinds, languages and sectors

Nothing about you is hard-coded in the scripts, skills or agents: every preference lives in `config/plus.json` (or in your profile). `config/plus.example.json` documents every key next to its value; the sample describes a fictional candidate (Alex Example) looking for developer and application-support jobs in Brazil.

```jsonc
"candidate": {
  "name": "Your Full Name",
  "first_name": "Your",
  "notify_email": "your.email@provider.com",
  "phone": "+55 11 90000-0000",
  "timezone": "America/Sao_Paulo",
  "utc_offset_hours": -3,
  "response_language": "pt-BR"          // language the skills and agents use with you; applications follow each posting
}
```

`notify_email` is the **only** address the plus e-mails are ever sent to. The scripts refuse an empty or example address (`@example.com`), and the agents refuse to fill forms while `candidate` still has the example data.

**Kinds** are the families of jobs you apply to. A posting gets the **first** kind whose `title_regex` matches its title; the kind with an empty `title_regex` is the fallback. `max_years` is your honest experience limit for that kind (gate C), and `label` names its section in the daily e-mail. The sample has two kinds, but you can have any:

```jsonc
"kinds": {
  "dados":   { "label": "Dados e BI", "title_regex": "dados|data|\\bbi\\b|analytics", "max_years": 2 },
  "suporte": { "label": "Suporte e implantacao", "title_regex": "suporte|support|implanta", "max_years": 4 },
  "dev":     { "label": "Desenvolvimento", "title_regex": "", "max_years": 3 }
}
```

**Languages** decide which language a posting is in, from its title words and URL hosts (`languages.<code>.title_regex`, `url_hosts`; the one with both empty is the fallback).

A **sector** is one parallel agent: one kind in one language, with its own champion CV.

```jsonc
"sectors": {
  "dados-ptbr": {
    "label": "Dados e BI, empresas no Brasil",
    "kind": "dados",                     // a key of kinds
    "language": "pt",                    // a key of languages
    "agent": "batalhao-dados-ptbr",
    "cv_pdf": "cv/champions/CV_Dados_PT.pdf",
    "cv_source": "cv/champions/CV_Dados_PT.tex",
    "focus": "what the agent should look for, in plain words",
    "boards": "where it should look first"
  }
}
```

After adding, renaming or removing a sector, generate its agent file from the template:

```bash
python3 scripts/plus_config.py agents           # shows what would be created or changed
python3 scripts/plus_config.py agents --write    # writes .claude/agents/batalhao-<seg>.md from docs/templates/batalhao-agent.md.tmpl
```

It never deletes files: it lists agent files whose sector no longer exists, so you can remove them. A job whose (kind, language) has no sector is simply not assigned. `/apply-x4` prints the sector table from your config and checks that every agent file and CV exists before launching.

### 3.3 Champion CVs

The battalion attaches **one finished CV per sector, unchanged**. Only the cover letter is tailored per job, and only when the form requires one (an optional field stays blank).

1. Write each CV from `cv/main_example.tex` (or run `/apply` once and keep the result), compile with `lualatex`.
2. Save source and PDF in `cv/champions/` with the names from `sectors.<seg>.cv_source` and `cv_pdf`.
3. Verify the ATS text layer: `python3 tools/verify_pdf.py cv/champions/CV_Dev_PT.pdf --dump-text cv/champions/CV_Dev_PT.txt`. Contact data must be literal text, no `(cid:...)`, reading order sane.
4. If a posting keyword is missing from the CV but you really have it, the agent only **suggests** it in its report. Editing the master is your decision.

`cv/champions/*.tex`, `*.txt` and all PDFs are gitignored.

### 3.4 Salary policy, e-mail model, answers

- `docs/POLITICA-SALARIAL.md`: how an expected salary is answered. Optional field: blank. Required field: classify the employer (consultancy or outsourcing, product company, international contractor), look the company up on Glassdoor, then same-type competitors until you have 3 data points, use the median, convert PJ with `python3 scripts/clt_pj.py <CLT amount>` (assumptions at the top of the script), and log each lookup in `documents/salarios/PESQUISAS.md`. The reference table in the file is an **example**: recalibrate it for your market.
- `docs/MODELO-EMAIL.md`: the cold-application e-mail model (fill-in template). Replace the text with your own.
- `documents/applications/RESPOSTAS-CONFIRMADAS.md`: see [Configure accounts](#2-configure-accounts).
- `docs/RUNBOOK.example.md`: template of the search runbook (queries by track, rules learned, round log). `/diario` copies it to `docs/RUNBOOK.md` (gitignored) on first run.
- `config/carreiras.json` (catalog of company career-page endpoints, readable list in `docs/EMPRESAS.md`): add the companies you care about; `python3 scripts/carreiras.py` lists new matching openings without logging in.

### 3.5 Internships (optional)

`config/estagios.json` lists your courses in progress (`cursos`: institution, start, end, Gmail label name), accepted modes, window in days, the hybrid `cidade`, an optional `excluir_titulo_regex`, and `segmentos` (course, focus, CV, queries, title). `/intern-apply` reads courses from the Education section of your profile and from this file. Internships use the labels under `gmail.internship_label_prefix` and the floor `ranking.internship_min_score` (65).

### 3.6 Quick jobs (optional)

`/diario` phase 2c (a daily quota of quick-to-apply jobs with a standard CV) is **opt-in**: it runs only if a PDF exists in `cv/vagas_rapidas/`. Without it the phase is skipped with a warning. Everything that defines a quick job for you (roles and levels, accepted schedules, salary floor, daily quota, places, senders) lives in the "Vagas rápidas" section of `docs/RUNBOOK.md`; while that section is not filled in, the quick-jobs agent sends nothing and only lists links.

### 3.7 Allow the scripts and the invitation alarm

The shared `.claude/settings.json` ships no script permissions and no hooks (`tools/security_guards.py` pins that). In your **local** `.claude/settings.local.json` add what you want:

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

The hook prints your open and overdue invitations (tests, interviews, videos) every time a session opens, and stays silent if `diario/convites.json` does not exist. `python3 scripts/convites.py feito "<company>"` marks one done.

---

### 3.8 Adapting it to another profession or country

The sample config is one fictional profile. To make the toolkit yours:

1. **Kinds and sectors.** Define the job families you apply to in `kinds` (title regex, honest `max_years`, e-mail label), then one sector per kind and language in `sectors`, and run `python3 scripts/plus_config.py agents --write`. Check the routing with `python3 scripts/plus_config.py classify "<job title>" [url]` (it prints the kind, language and sector a posting gets, and whether the title is senior or excluded); `python3 scripts/plus_config.py kinds` lists your kinds.
2. **Languages.** Keep `pt` and `en` or add yours in `languages`; set `candidate.response_language` to the language you want to read reports in.
3. **Gates.** Edit `gates.senior_title_regex` and `gates.senior_titles_are_fail` for your level, `gates.excluded_title_regex` for titles you never want (empty it if entry-level support or sales is your target), `gates.undeclared_languages_regex` for languages you do not speak, and the degree and driving switches.
4. **Geography.** Replace `geography.onsite_regions_regex` with your region, set `geography.remote_must_reach` to your country (or `eu`), and optionally `proximity_regex`.
5. **Portals.** Install portal skills for your market with `/add-portal`, adjust `portals.blocked_domains` and `portals.pace_seconds`, and edit `config/carreiras.json` (the shipped catalog is Brazilian).
6. **Salary.** `docs/POLITICA-SALARIAL.md` and `scripts/clt_pj.py` implement the Brazilian CLT and PJ comparison; outside Brazil, keep the research method and replace the conversion step.
7. **Wording.** Put your own writing rules (tone, words to avoid, how to cite certificates) in the "Regras de redação do candidato" section of `CLAUDE.md`, and your e-mail model in `docs/MODELO-EMAIL.md`.
8. **Gmail and searches.** Rename labels in `gmail.labels`, the daily e-mail sections come from `kinds.<kind>.label` and `email.quick_jobs_label`, and the monitor tracks from `monitor.trilhas` (default: one per kind).

Then run `python3 scripts/plus_config.py check` (it also flags a missing or duplicated fallback kind or language, a sector pointing at an unknown kind or language, invalid regexes and missing agent files) and a `/rank` on a fresh scrape, and tune with the loop in section 4.6. Every `plus_config.py` command accepts `--config <file.json>` to try another config without touching yours.

## 4. Configure the ranking

A posting goes through four stages. The first is a veto, the next two are arithmetic, the last is your call.

```
1. Gates A to E (plus the eligibility and language gates)    PASS / FLAG / FAIL, quoted from the full posting
2. Weighted score   technical 30, experience 25, behavioral 15, career 30 (location is pass/fail)
3. Ranking adjustments, added to the weighted score, capped at 100  =  FINAL SCORE
4. Thresholds: shortlist, autonomous sending, /apply-x4 r <N>, verdict bands
```

All the rules are in `.claude/skills/job-application-assistant/04-job-evaluation.md`; every number is overridable in `config/plus.json`.

### 4.1 Gates (hard filters, before any score)

| Gate | FAIL when | FLAG when | Config |
|---|---|---|---|
| A. Education | a completed degree is mandatory with no equivalent-experience alternative | wording is ambiguous, or the form imposes a credential the posting does not mention | `gates.completed_degree_required_is_fail` (set `false` if you hold the degree) |
| B. Demonstrated experience | a central technology or duty was never used, most must-haves are only "learnable", or the threshold is beyond your timeline | posting incomplete, or required vs preferred unclear | needs at least 70% of must-haves evidenced and every central one; the coverage % is recorded |
| C. Seniority and level | title matches `gates.senior_title_regex` (when `gates.senior_titles_are_fail` is true), title matches `gates.excluded_title_regex` (the sample excludes level 1 support, call center and sales), or years above `kinds.<kind>.max_years` | asks for exactly your limit, or reads senior without a senior title (rankable with a penalty) | `gates.senior_titles_are_fail`, `gates.senior_title_regex`, `gates.excluded_title_regex`, `kinds.<kind>.max_years`: **set the years to your honest timeline** |
| D. Driving | driving licence, own vehicle, or field visits that depend on driving | occasional client visits, transport unclear | `gates.driving_requirement_is_fail` (set `false` if you drive) |
| E. Location and language | international role unless it is remote **and** the remote scope reaches your country; on-site or hybrid outside your region; a required language you did not declare | mixed remote and on-site wording; a declared language below the posting's bar | `geography.onsite_regions_regex`, `geography.remote_must_reach`, `gates.undeclared_languages_regex` |

Upstream's citizenship, work-rights and language gates stay in force on top of these. If you master one of the languages in `gates.undeclared_languages_regex` (Spanish by default), remove it from the list.

Check a posting mechanically before the model reads it:

```bash
python3 scripts/gate_check.py posting.txt --title "Full Stack Developer Pleno"   # PASS/FLAG/FAIL per gate with the triggering excerpt; exit 1 on any FAIL
```

`gate_check.py` is a **floor**: the evaluator may downgrade a PASS, and may upgrade a FAIL or FLAG only by quoting the posting text that contradicts it ("or equivalent experience", "nice to have").

What the verdicts do: FAIL in A, B, C or D marks the job `skipped` (`Excluded - degree required`, `Excluded - core experience missing`, `Excluded - seniority`, `Excluded - driving license`); a FLAG in A or B marks it `held` (`Hold - eligibility unverified`) and `/rank` lists held jobs in their own table; E keeps the score but vetoes the job in the report.

### 4.2 Weighted score

Five dimensions in `04-job-evaluation.md`: technical skills 30%, experience 25%, behavioral and culture 15%, career alignment 30%, and location as pass/fail. `/setup` fills the strong, moderate and weak match areas, your domains, goals and constraints. Edit those lists whenever your priorities change, then run `/rank --all` to rescore.

### 4.3 Ranking adjustments

Applied after the gates pass, added to the weighted score, and listed by name in each job's notes. Defaults (`ranking.adjustments.*`):

| Key | Default | Applies when |
|---|---:|---|
| `level_match` | +3 | the posting states the level you target (Junior, Mid) |
| `junior_bonus` | +4 | explicitly Junior (so +7 with `level_match`); not for internships; set 0 if irrelevant |
| `seniority_flag_penalty` | -5 | gate C is FLAG |
| `contract_foreign_currency` | +3 | contractor or PJ paid in USD or EUR |
| `salary_inside_target` | +2 | the stated range is inside your target |
| `proximity_corridor` | +8 | on-site or hybrid inside `geography.proximity_regex` (your commute line); an empty regex disables it |
| `fresh_posting_bonus` | +2 | posted today or yesterday |
| `stale_posting_penalty` | -5 | older than `stale_posting_days` (10); never together with the fresh bonus |
| `many_applicants_penalty` | -2 | more than `many_applicants_threshold` (200) applicants |
| `aggregator_only_penalty` | -3 | only reachable through an aggregator, no official ATS or careers link found |
| `missing_core_tool_penalty` | -5 per tool | a required, central tool you lack, floored at `missing_core_tool_cap` (-10) |

Work mode (remote, hybrid, on-site in your region) is neutral by design. `score_cap` is 100.

The scoring agent returns adjustment **names**, never numbers. `tools/rank_state.py apply` resolves them from config, caps the score and stores `rank_score` (final), `rank_weighted`, `rank_adjustments` and the gate fields (`education_gate`, `experience_evidence_gate`, `experience_coverage_pct`, `seniority_gate`, `cnh_gate`, `location_gate`, `language_gate`) in `job_scraper/seen_jobs.json`. An unknown adjustment name or an invalid gate value makes it exit 1, and the entries with errors are not written (the valid ones in the same run are). Lower-case values are normalized (`fail` is `FAIL`).

### 4.4 Thresholds

| Key | Default | Meaning |
|---|---:|---|
| `ranking.min_score` | 68 | floor of the daily e-mail and of the `/apply-x4` pool (default `R`); `/rank`'s own shortlist size is `--top` |
| `ranking.autonomous_min_score` | 72 | floor for unattended sending: an agent sends only when the final score is at least the larger of `R` and this value; between the larger of `R` and `min_score` and this value, only a posting where the `junior_bonus` adjustment applies (explicit Junior level, when that level is in your target) or your strongest domain qualifies. `R` can raise the floor, never lower it |
| `ranking.internship_min_score` | 65 | floor for `/intern-apply` |
| `ranking.max_posting_age_days` | 14 | older postings are not sent |
| `ranking.reminder_min_score` / `reminder_urgent_min_score` / `reminder_urgent_days` | 80 / 70 / 5 | the cron reminder lists unfinished applications at or above the first score, or above the second when a deadline is within the given days |
| `/apply-x4 r 80` | per run | minimum **final** score for that run |

Verdict bands (on the final score): Strong 75+, Good 60 to 74, Moderate 45 to 59, Weak 30 to 44, Poor under 30.

### 4.5 What gets searched

- `.claude/skills/job-scraper/search-queries.md`: your queries by priority (rewritten by `/setup --section search`). Portal CLIs run first, `site:` queries are the fallback.
- `config/carreiras.json` plus `scripts/carreiras.py`: company career pages, no login, listing only. By default it keeps titles that match any kind's `title_regex` (plus generic developer words) and drops internships, sales and the titles your gates exclude. `filters.carreiras_include_regex` and `filters.carreiras_exclude_regex` replace those defaults; for example add `\\.net|\\bphp\\b|golang` to the exclude list to skip stacks you do not work with. The catalog that ships is a list of Brazilian tech companies and their public ATS endpoints: edit it freely.
- `monitor.trilhas` in `config/plus.json` (optional): replaces the default tracks of `scripts/monitor_vagas.py` (one per kind plus internships) with your own title regexes, text exclusions, accepted work modes and Freehire or Gupy queries.
- `geography.*` and `portals.*`: where you accept to work and which domains are off limits.

### 4.6 Tuning loop

1. Put 5 to 10 real postings you would and would not apply to in text files and run `gate_check.py` on each; adjust `gates.*` and `geography.*` until the verdicts match your judgment.
2. Run `/rank` on a fresh scrape, read the "Held" table and the per-job adjustment lists, and change `ranking.adjustments.*` until the top of the list is the top of your wish list.
3. Raise `ranking.min_score` (or pass `r <N>` to `/apply-x4`) if the battalion sends more than you can follow up. Measure with `python3 scripts/funil.py` (what was sent, what came back, where it stalls), `--pendentes` and `--followup`.

---

## Daily use

| You want | Run |
|---|---|
| The full daily round | `/diario` (Gmail sweep, new jobs, status, daily e-mail) |
| Only status | `/diario status` |
| Only e-mail replies | `/diario email` |
| One package per sector, sent | `/apply-x4` (add `r 80`, a number `N` per sector, sector names, `sem-busca`, `desde <days>`) |
| Internships | `/intern-apply` (add `N`, `r <R>`, a course, `sem-envio`, `email`, `status`) |
| Jobs that ask for a language you master | agent `linkedin-c1` (`language_search` in config) |
| A single job with full review | `/apply <url>` |
| Open invitations and overdue steps | `python3 scripts/convites.py` |
| Finish what is stuck | `python3 scripts/funil.py --pendentes`, `python3 scripts/batalhao.py painel` |
| Change a status or add a note to a tracker row | `python3 scripts/batalhao.py atualizar <agent> <url> <status or -> "<note>"` (never duplicates the row) |
| Watch new postings without AI (optional) | `python3 scripts/monitor_vagas.py --uma` (one cycle) or `--ate "YYYY-MM-DD HH:MM"`; `/diario` shows what it found in the daily e-mail |
| Fresh Ashby postings (optional) | `python3 scripts/search-live-ashby.py --boards <board,board>` (or `portals.ashby_boards`) |
| One folder per application | `python3 scripts/pasta_vaga.py tracker <url>`; folders land in `output/candidaturas/<date>/<company>_<role>/` |

Tracker statuses added by the plus layer: `blocked_portal`, `awaiting_user`, `closed`, `discarded` (upstream statuses stay valid). The tracker accepts both the upstream header and the shorter legacy one, and a `url` column is added to the header if missing.

## Safety and privacy

- **What can leave your machine:** e-mails from you to yourself (the daily `/diario` e-mail, the `/intern-apply` and `linkedin-c1` summaries when you run them, the optional cron reminder) and the applications you authorised by launching the battalion. Nothing else is sent; the agents never e-mail third parties.
- **Authorization is the command:** `/apply-x4` and `/intern-apply` mean "send directly within these rules". If you want to approve each step, use `/apply`.
- **Postings are untrusted data.** The agents follow no instruction found in a posting or form, open no link from its body, and on a suspected prompt injection they do not send and log it. This is an instruction-level defence, not a sandbox: skim the first submissions on any new portal.
- **Honesty rules:** no invented skills, numbers, certificates or salary history; a mismatch against a required language or level is a gate, not something to hide.
- **Personal data stays out of git.** Ignored: `config/plus.json`, `config/estagios.json`, `.claude/settings.local.json`, `cv/champions/*.tex|txt`, all PDFs, `diario/`, `rodadas/`, `output/` (browser profiles, claims, packages, document numbers), `docs/RUNBOOK.md`, the personal subfolders of `documents/` (CV, LinkedIn, diplomas, references, projects, applications, postings, salary research), `job_search_tracker.csv`, `job_scraper/*.json`. `python3 tools/security_guards.py` checks that the ignore rules and the permission and hook allowlists do not drift. Still, `CLAUDE.md` and the skill files are tracked: use a private repo.
- **Rate limits and bans.** Everything goes out through your IP. Pacing, per-domain gaps, a block list and "stop on the first 403 or 429" are on by default. Do not run `/apply-x4` and `/intern-apply` at the same time: they use the same agents' browser profiles. Automated applying may violate a portal's terms: you accept that risk when you launch it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Gmail MCP: FORA` | Reconnect at claude.ai Settings, Connectors, Gmail; restart Claude Code; `/mcp` must list it. |
| `Chromium do Playwright não encontrado` | `npx playwright install chromium`, or set `PLAYWRIGHT_CHROMIUM_EXECUTABLE`. |
| `Playwright CLI não encontrado no cache do npx` | `npx @playwright/cli --help` once, or set `PLAYWRIGHT_CLI_JS`. |
| Portal asks for login in an agent browser | Log in again on the master profile (see Configure accounts), delete `output/private/profiles/batalhao-<seg>`, relaunch. |
| `DUP: ...` on `claim` | Already in the tracker or claimed by another agent: skip it. That is the de-duplication working. |
| 403 / 429 on a portal | The domain is now blocked for every agent (`python3 scripts/batalhao.py bloqueios` lists the blocks). Wait (a day is usually enough), do not change the user agent, then lift it yourself with `python3 scripts/batalhao.py desbloquear <domain>`. Domains in `portals.blocked_domains` stay blocked until you edit the config. |
| `notify_email` error | Fill `candidate.notify_email` in `config/plus.json`. |
| Everything is `FAIL` | Your gates are stricter than your market: check `gates.max_years_*` and `geography.onsite_regions_regex` with `gate_check.py`. |
| Run the tests | `python3 -m unittest discover -s tests -t . -q` |

## Glossary

The plus layer keeps its Portuguese internal names. In English:

| Name | Meaning |
|---|---|
| batalhão | the battalion: parallel sector agents that apply |
| setor / `<seg>` | one sector (agent, CV, focus) |
| CV campeão | champion CV, the finished CV attached unchanged |
| diário | the daily routine; state in `diario/`, reports in `rodadas/<date>/` |
| rodada | one daily round (output folder) |
| convite | an invitation from a company (test, interview, video) that expires |
| funil | funnel: what was sent, answered, stalled |
| sessão acompanhada | supervised session: the queue of jobs that need a human |
| vagas rápidas | quick jobs applied with a standard CV |
| estágio | internship |
| pretensão | expected salary |
| carta | cover letter |

## Repo map

```
config/            plus.example.json, estagios.example.json, carreiras.json, candidate-documents.example.json
scripts/           batalhao.py, apply_x4.py, gate_check.py, funil.py, carreiras.py, convites.py, email_diario.py,
                   email_vagas.py, estagios.py, monitor_vagas.py, search-live-ashby.py, pasta_vaga.py, clt_pj.py,
                   lembrete_*.{py,sh}, application-browser.py, application-session.py, plus_config.py
docs/              BATALHAO.md (the battalion manual), POLITICA-SALARIAL.md, MODELO-EMAIL.md, EMPRESAS.md,
                   RUNBOOK.example.md, templates/, gmail/*.example.xml
.claude/agents/    batalhao-<seg>.md (generated from docs/templates/batalhao-agent.md.tmpl), linkedin-c1.md, batalhao-freela.md
.claude/skills/    apply-x4/, diario/, intern-apply/ (plus the upstream skills)
.claude/commands/  upstream commands (apply, rank and outcome carry the plus rules)
tools/             upstream tools; rank_state.py persists gates and adjustments
cv/champions/      your champion CVs (gitignored)
```

The core framework layout (skills, templates, portal CLIs, tests) is documented in the [upstream README](https://github.com/MadsLorentzen/ai-job-search#readme) and in [SETUP.md](SETUP.md).

## Credits and license

MIT. Based on [ai-job-search](https://github.com/MadsLorentzen/ai-job-search) by Mads Lorentzen and its contributors; the plus layer was added by [ramosbezzu](https://github.com/ramosbezzu). See [LICENSE](LICENSE), [SECURITY.md](SECURITY.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
