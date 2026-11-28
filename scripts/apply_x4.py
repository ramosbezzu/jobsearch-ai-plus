#!/usr/bin/env python3
"""Apoio do /apply-x4: pool de vagas por setor (as sementes de cada agente do batalhão).

Uso (rodar da raiz do repo):
  pool [--per N] [--days D] [--min 68]   candidatas por setor (JSON) com score >= min e todos os gates PASS
                                          (FLAG também fica fora; --min padrão: ranking.min_score de config/plus.json);
                                          título acima do nível ou excluído (gates) também fica fora

Setores: os de config/plus.json (sectors), os mesmos do batalhão. Cada vaga vai para o setor configurado com o mesmo
(tipo, idioma): o tipo é o primeiro de `kinds` cuja title_regex casa com o título (o tipo com title_regex vazia é o
padrão) e o idioma é o primeiro de `languages` cuja title_regex ou url_hosts casam (o vazio é o padrão). Sem setor para a
combinação, a vaga fica de fora. Para ver como uma vaga seria classificada:
  python3 scripts/plus_config.py classify "<título>" [url]
A reserva, o registro no tracker e o envio são do batalhão: cada agente usa `python3 scripts/batalhao.py claim|record <setor> ...`
(ver docs/BATALHAO.md).
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batalhao as b  # noqa: E402
import plus_config as pc  # noqa: E402

SECTORS = pc.sector_ids()


def kind_of(title):
    """Tipo da vaga pelo título (plus_config.kind_of: kinds de config/plus.json)."""
    return pc.kind_of(title)


def language_of(title, url):
    """Idioma da vaga pelo título e pelo endereço (plus_config.language_of: languages de config/plus.json)."""
    return pc.language_of(title, url)


def sector_of(title, url, notes=None):
    """Id do setor configurado para (tipo, idioma) da vaga, ou None se o candidato não tem setor para ela."""
    return pc.sector_of(title, url)


def gate_keys():
    """Gates que precisam estar PASS (ou ausentes) no seen_jobs.json (ver plus_config.eligibility_gate_keys)."""
    return pc.eligibility_gate_keys()


def cmd_pool(per=3, days=7, minimum=None):
    minimum = pc.min_score() if minimum is None else minimum
    if not b.SEEN.exists():
        pc.die('job_scraper/seen_jobs.json não existe. Rode /scrape e /rank antes de montar o pool.')
    seen = json.loads(b.SEEN.read_text(encoding='utf-8'))['seen']
    rows = b.tracker_rows()
    claims = b.load_claims()
    hoje = pc.today_date()
    cutoff = (hoje - dt.timedelta(days=days)).isoformat()
    pool = {s: [] for s in SECTORS}
    for key, v in seen.items():
        if v.get('tipo') == 'estagio':  # estágios são do /intern-apply
            continue
        if v.get('status') != 'ranked' or (v.get('rank_score') or 0) < minimum:
            continue
        if (v.get('rank_date') or '') < cutoff:
            continue
        if pc.ineligible_reason(v, hoje):  # gate FAIL, senioridade, título acima do nível, anúncio velho
            continue
        title, company, url = v.get('title', ''), v.get('company', ''), v.get('url', '')
        notes = v.get('notes', '')
        if b.duplicate_reason(company, title, url, claims, 'x4', rows):
            continue
        sector = sector_of(title, url, notes)
        if sector is None or sector not in pool:
            continue
        pool[sector].append({
            'key': key, 'score': v.get('rank_score'), 'company': company, 'title': title, 'url': url,
            'posted': v.get('posted') or v.get('posted_date'), 'rank_date': v.get('rank_date'), 'notes': notes})
    for s in SECTORS:
        pool[s].sort(key=lambda j: j.get('posted') or '', reverse=True)
        pool[s].sort(key=lambda j: j['score'] or 0, reverse=True)
        pool[s] = pool[s][:per]
    print(json.dumps(pool, ensure_ascii=False, indent=2))
    return 0


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == 'pool':
        opts = {'--per': 3, '--days': 7, '--min': None}
        for i in range(0, len(args), 2):
            if args[i] not in opts or i + 1 >= len(args):
                print(__doc__)
                return 2
            opts[args[i]] = int(args[i + 1])
        return cmd_pool(opts['--per'], opts['--days'], opts['--min'])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
