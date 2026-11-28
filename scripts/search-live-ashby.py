#!/usr/bin/env python3
"""Lê quadros Ashby oficiais ao vivo e lista só as vagas publicadas nos últimos N dias que casam com o título.

Uso (rodar da raiz do repo):
  python3 scripts/search-live-ashby.py [--boards slug1,slug2] [--titulo "regex"] [--dias 14]

Quadros: --boards, senão portals.ashby_boards de config/plus.json, senão as empresas com ats=ashby de config/carreiras.json.
Título: --titulo, senão a união das title_regex dos tipos de vaga (kinds de config/plus.json) com palavras genéricas
de desenvolvimento de software (plus_config.title_include_pattern), casada com o título sem acento e em minúsculas.
Dias: --dias, senão ranking.max_posting_age_days. Grava output/ashby-fresh.json e imprime uma linha por vaga:
  idade_em_dias quadro título local link
Só lê a API pública de listagem (api.ashbyhq.com/posting-api/job-board/<slug>), com 4 leituras em paralelo.
"""
import argparse
import concurrent.futures
import datetime
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

def titulo_padrao():
    """Regex padrão do título: a mesma do carreiras.py (kinds + palavras genéricas de desenvolvimento)."""
    return pc.title_include_pattern()


def quadros(arg):
    if arg:
        return [x.strip() for x in arg.split(',') if x.strip()]
    config = pc.section('portals').get('ashby_boards') or []
    if config:
        return list(config)
    lista = pc.WS / 'config/carreiras.json'
    if lista.is_file():
        try:
            return [e['slug'] for e in json.loads(lista.read_text(encoding='utf-8')).get('empresas', []) if e.get('ats') == 'ashby' and e.get('slug')]
        except (ValueError, TypeError):
            return []
    return []


def buscar(board, regex, corte, agora):
    url = f'https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8', 'replace'))
        rows = []
        for j in data.get('jobs', []):
            if not pc.matches(regex, j.get('title', '')):
                continue
            try:
                publicada = datetime.datetime.fromisoformat(j['publishedAt'].replace('Z', '+00:00'))
            except (KeyError, ValueError):
                continue
            if publicada < corte or publicada > agora:
                continue
            rows.append({'board': board, **j, 'age_days': round((agora - publicada).total_seconds() / 86400, 2)})
        return {'board': board, 'source': url, 'retrieved_at': agora.isoformat(), 'total_active': len(data.get('jobs', [])), 'jobs': rows}
    except Exception as exc:  # um quadro fora do ar não derruba a leitura dos outros
        return {'board': board, 'error': type(exc).__name__, 'jobs': []}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--boards')
    ap.add_argument('--titulo')
    ap.add_argument('--dias', type=int, default=pc.max_posting_age_days())
    a = ap.parse_args()
    boards = quadros(a.boards)
    if not boards:
        pc.die('Nenhum quadro Ashby informado. Use --boards, portals.ashby_boards em config/plus.json '
               'ou empresas com ats=ashby em config/carreiras.json.')
    regex = pc.rx(a.titulo or titulo_padrao(), '--titulo')
    agora = datetime.datetime.now(datetime.timezone.utc)
    corte = agora - datetime.timedelta(days=a.dias)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda b: buscar(b, regex, corte, agora), boards))
    destino = pc.WS / 'output' / 'ashby-fresh.json'
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({'cutoff': corte.isoformat(), 'results': results}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for result in results:
        for j in sorted(result['jobs'], key=lambda j: j['age_days']):
            print(j['age_days'], j['board'], j['title'], j.get('location'), j.get('jobUrl'))
    print('Quadros oficiais consultados:', len(results), 'erros:', sum('error' in r for r in results))


if __name__ == '__main__':
    main()
