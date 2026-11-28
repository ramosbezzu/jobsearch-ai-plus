#!/usr/bin/env python3
"""Monitor das paginas de carreira proprias das empresas (sem login, so endpoints publicos de listagem).

Uso (rodar da raiz do repo):
  python3 scripts/carreiras.py                 # vagas novas (ineditas) que casam com o perfil
  python3 scripts/carreiras.py --todas         # todas as que casam, mesmo ja vistas
  python3 scripts/carreiras.py --empresa totvs # so uma empresa (trecho do nome)
  python3 scripts/carreiras.py --json          # saida JSON (para o agente de busca)
  python3 scripts/carreiras.py --sem-marcar    # nao grava o estado (teste)

A lista de empresas e ATS fica em config/carreiras.json, no formato
  {"atualizado": "AAAA-MM-DD", "empresas": [{"nome", "tipo", "ats", "slug", "login"}]}
(catalogo legivel em docs/EMPRESAS.md). Estado em job_scraper/carreiras_seen.json. Uma requisicao por empresa,
com pausa entre elas. So lista: a candidatura continua pelo fluxo do docs/BATALHAO.md, na URL oficial que este script imprime.
Filtros de titulo (config/plus.json, secao filters; casam com o titulo sem acento e em minusculas):
  incluir  filters.carreiras_include_regex; vazio = a uniao das title_regex nao vazias de kinds mais palavras genericas
           de desenvolvimento de software (desenvolv, developer, programador, software engineer, engenheiro de
           software, full stack, back end, front end)
  excluir  sempre: estagio, aprendiz e vendas; gates.senior_title_regex (quando gates.senior_titles_are_fail) e
           gates.excluded_title_regex; mais filters.carreiras_exclude_regex, se preenchido (ex.: as stacks com que voce
           nao trabalha: \\.net|\\bphp\\b|golang)
Empresas com ats senior ou remotar buscam pelos `termos` da entrada em config/carreiras.json; sem eles, pelas palavras
dos rotulos de kinds (plus_config.search_terms).
"""
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

WS = pc.WS
LISTA = WS / 'config/carreiras.json'
ESTADO = WS / 'job_scraper/carreiras_seen.json'
TRACKER = pc.tracker_path()
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'

# Exclusao base, sempre: estagio (fluxo proprio, /intern-apply), aprendiz e vendas.
FORA_BASE = (r'est[aá]gi|estagi[aá]ri|\bintern(ship)?\b|aprendiz|\bvendas\b|vendedor|comercial|\bsdr\b|\bbdr\b|closer|'
             r'executiv[oa] de (vendas|contas)|account executive|sales representative')


class Filtro:
    """Regex que casa com o titulo sem acento e em minusculas (ou so em minusculas); None nao casa com nada."""

    def __init__(self, regex):
        self.regex = regex

    def search(self, texto):
        if self.regex is None:
            return None
        return self.regex.search(pc.fold(texto)) or self.regex.search((texto or '').lower())


def filtros():
    """(filtro do que queremos, filtro do que descartamos), pelos padroes e por config/plus.json (filters, gates)."""
    cfg = pc.section('filters')
    quero = pc.rx(cfg.get('carreiras_include_regex') or pc.title_include_pattern(), 'filters.carreiras_include_regex')
    fora = [FORA_BASE]
    if pc.senior_excluded() and pc.senior_title_rx():
        fora.append(pc.section('gates').get('senior_title_regex'))
    if pc.excluded_title_rx():
        fora.append(pc.section('gates').get('excluded_title_regex'))
    if cfg.get('carreiras_exclude_regex'):
        fora.append(cfg['carreiras_exclude_regex'])
    pc.rx(cfg.get('carreiras_exclude_regex') or '', 'filters.carreiras_exclude_regex')  # erro claro se invalida
    return Filtro(quero), Filtro(pc.rx('|'.join(f'(?:{p})' for p in fora), 'filters.carreiras_exclude_regex'))


def carregar_lista():
    if not LISTA.is_file():
        pc.die('config/carreiras.json não encontrado. Ele vem com o repo (git pull) ou crie um no formato '
               '{"atualizado": "AAAA-MM-DD", "empresas": [{"nome": "...", "tipo": "...", "ats": "gupy", "slug": "...", "login": "sim|nao"}]}.')
    try:
        dados = json.loads(LISTA.read_text(encoding='utf-8'))
        return [e for e in dados['empresas'] if isinstance(e, dict)]
    except (ValueError, KeyError, TypeError) as exc:
        pc.die(f'config/carreiras.json inválido ({type(exc).__name__}: {exc}). Esperado: {{"empresas": [{{"nome", "ats", "slug", ...}}]}}.')


def get(url, headers=None, data=None, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*', **(headers or {})}, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def gupy(e):
    page = get(f"https://{e['slug']}.gupy.io/")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    jobs = json.loads(m.group(1))['props']['pageProps'].get('jobs', []) if m else []
    return [{'id': str(j['id']), 'title': j.get('title') or j.get('name', ''),
             'url': f"https://{e['slug']}.gupy.io/jobs/{j['id']}",
             'modo': str(j.get('workplaceType') or (j.get('workplace') or {}).get('workplaceType') or '')} for j in jobs]


def inhire(e):
    rota = 'https://api.inhire.app/job-posts/public/pages' + (f"/careerPage/{e['pagina']}" if e.get('pagina') else '')
    data = json.loads(get(rota, {'X-Tenant': e['slug']}))
    return [{'id': j['jobId'], 'title': j.get('displayName', ''), 'modo': str(j.get('workplaceType') or ''),
             'url': f"https://{e['slug']}.inhire.app/vagas/{j['jobId']}"} for j in data.get('jobsPage', [])]


def greenhouse(e):
    data = json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{e['slug']}/jobs"))
    return [{'id': str(j['id']), 'title': j['title'], 'url': j['absolute_url'],
             'modo': (j.get('location') or {}).get('name', ''), 'data': (j.get('updated_at') or '')[:10]} for j in data['jobs']]


def lever(e):
    data = json.loads(get(f"https://api.lever.co/v0/postings/{e['slug']}?mode=json"))
    out = []
    for j in data:
        cat = j.get('categories') or {}
        local = f"{cat.get('location', '')} {j.get('workplaceType', '')}"
        if e.get('pais') and e['pais'].lower() not in (local + ' ' + str(j.get('country', ''))).lower():
            continue
        out.append({'id': j['id'], 'title': j['text'], 'url': j['hostedUrl'], 'modo': local.strip(),
                    'data': dt.date.fromtimestamp(j['createdAt'] / 1000).isoformat() if j.get('createdAt') else ''})
    return out


def solides(e):
    data = json.loads(get(f"https://apigw.solides.com.br/jobs/v3/home/vacancy?slug={e['slug']}&page=1&take=100"))
    return [{'id': str(j['id']), 'title': j.get('title', ''), 'modo': str(j.get('jobType') or ''),
             'url': f"https://{e['slug']}.vagas.solides.com.br/vaga/{j['id']}"} for j in data['data']['data']]


def quickin(e):
    data = json.loads(get(f"https://api.quickin.io/public/{e['account_id']}/jobs?page=1&limit=50"))
    itens = data.get('docs') or data.get('data') or data.get('jobs') or []
    return [{'id': str(j.get('_id') or j.get('id')), 'title': j.get('title', ''), 'modo': str(j.get('remote') or ''),
             'url': f"https://jobs.quickin.io/{e['slug']}/jobs/{j.get('_id') or j.get('id')}"} for j in itens]


def totvs(e):
    page = get(f"https://atracaodetalentos.totvs.app/{e['slug']}")
    out = []
    for tag in re.findall(r'<[a-z]+\b[^>]*data-title="[^>]*>', page):
        attr = dict(re.findall(r'data-([a-z-]+)="([^"]*)"', tag))
        url = attr.get('page-url', '')
        m = re.search(r'/(\d+)(?:/|$)', url)
        if not m:
            continue
        if url.startswith('/'):
            url = 'https://atracaodetalentos.totvs.app' + url
        out.append({'id': m.group(1), 'title': html.unescape(attr.get('title', '')), 'url': url,
                    'modo': html.unescape(f"{attr.get('remote-string', '')} {attr.get('city-name', '')}").strip()})
    return out


def recrutai(e):
    base = f"https://{e['slug']}.jobs.recrut.ai"
    bloco = json.loads(get(f"{base}/company/public-jobs/vagas/*/*/*/?search="))['html']
    out = []
    for cod, titulo, resto in re.findall(r'<a href="/vagas/job/([A-Z0-9]+)">(.*?)</a></td>(.*?)</tr>', bloco, re.S):
        modo = re.search(r'<b>(.*?)</b>', resto)
        out.append({'id': cod, 'title': html.unescape(titulo), 'url': f'{base}/vagas/job/{cod}',
                    'modo': modo.group(1) if modo else ''})
    return out


def senior(e):
    url = ('https://platform.senior.com.br/t/senior.com.br/bridge/1.0/anonymous/rest/hcm/'
           'careersmanagercandidate/queries/searchVacancies')
    out = []
    for termo in e.get('termos') or pc.search_terms():
        for pagina in range(e.get('paginas', 8)):
            corpo = json.dumps({'page': pagina, 'size': 100, 'filter': termo}).encode()
            data = json.loads(get(url, {'Content-Type': 'application/json'}, corpo))
            for it in data.get('contents', []):
                v, c = it.get('vacancy', {}), it.get('company', {})
                if e.get('tenants') and c.get('tenant') not in e['tenants']:
                    continue
                loc = v.get('localization') or {}
                out.append({'id': str(v.get('id')), 'title': v.get('title', '').strip(), 'empresa': c.get('name', ''),
                            'modo': f"{'/'.join(v.get('jobModel') or [])} {loc.get('city', '')}".strip(),
                            'data': (v.get('publication') or {}).get('startDate', ''),
                            'url': 'https://vemprasenior.portaldetalentos.senior.com.br/jobs/' + str(v.get('id'))
                                   if c.get('tenant') == 'senior' else
                                   f"https://{c.get('tenant')}.portaldetalentos.senior.com.br/jobs/{v.get('id')}"})
            if pagina + 1 >= data.get('totalPages', 1):
                break
            time.sleep(0.5)
    return out


def github(e):
    data = json.loads(get(f"https://api.github.com/repos/{e['slug']}/issues?state=open&per_page=50",
                          {'Accept': 'application/vnd.github+json'}))
    return [{'id': str(j['number']), 'title': j['title'], 'url': j['html_url'], 'data': j['created_at'][:10],
             'modo': ', '.join(l['name'] for l in j.get('labels', []))} for j in data if 'pull_request' not in j]


def remotar(e):
    out = []
    for termo in e.get('termos') or pc.search_terms():
        data = json.loads(get(f"https://api.remotar.com.br/jobs?search={urllib.parse.quote(termo)}&page=1"))
        for j in data.get('data', []):
            out.append({'id': str(j['id']), 'title': j.get('title', ''), 'empresa': f"{(j.get('company') or {}).get('name', '')} (via Remotar)",
                        'url': j.get('externalLink') or f"https://remotar.com.br/job/{j['id']}",
                        'modo': 'remoto', 'data': (j.get('createdAt') or '')[:10]})
    return out


def capgemini(e):
    data = json.loads(get('https://cg-jobstream-api.azurewebsites.net/api/job-search?country_code=br-pt&size=100&page=1'))
    return [{'id': str(j.get('id') or j.get('ref')), 'title': j.get('title', ''), 'modo': j.get('location', ''),
             'url': j.get('apply_job_url') or 'https://www.capgemini.com/br-pt/carreira/busca-de-vagas/'}
            for j in data.get('data', [])]


FONTES = {'gupy': gupy, 'inhire': inhire, 'greenhouse': greenhouse, 'lever': lever, 'solides': solides,
          'quickin': quickin, 'totvs': totvs, 'recrutai': recrutai, 'senior': senior, 'github': github,
          'remotar': remotar, 'capgemini': capgemini}


def main():
    args = sys.argv[1:]
    if '-h' in args or '--help' in args:
        print(__doc__)
        return 0
    filtro = args[args.index('--empresa') + 1].lower() if '--empresa' in args else None
    quero, fora = filtros()
    empresas = [e for e in carregar_lista() if e.get('ats') in FONTES]
    if filtro:
        empresas = [e for e in empresas if filtro in e['nome'].lower()]
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    tracker = TRACKER.read_text(encoding='utf-8').lower() if TRACKER.exists() else ''
    hoje = pc.today()
    achadas, erros = [], []
    for e in empresas:
        try:
            vagas = FONTES[e['ats']](e)
        except Exception as exc:  # um portal fora do ar nao derruba a rodada
            erros.append(f"{e['nome']} ({e['ats']}): {type(exc).__name__} {str(exc)[:80]}")
            continue
        finally:
            time.sleep(1.5)
        vistos = set()
        for v in vagas:
            chave = f"{e['ats']}:{e.get('slug', e['nome'])}:{v['id']}"
            if chave in vistos or not v.get('title'):
                continue
            vistos.add(chave)
            alvo = v['title'] + (' ' + v.get('modo', '') if e['ats'] == 'github' else '')
            if not quero.search(v['title']) or fora.search(alvo):
                continue
            nova = chave not in estado
            if nova and '--sem-marcar' not in args:
                estado[chave] = hoje
            ja = v['url'].lower().split('?')[0] in tracker
            if (nova or '--todas' in args) and not ja:
                achadas.append({'empresa': v.pop('empresa', '') or e['nome'], 'tipo': e.get('tipo', ''), 'ats': e['ats'],
                                'login': e.get('login', '?'), 'vista_em': estado.get(chave, hoje), **v})
    if '--sem-marcar' not in args:
        ESTADO.parent.mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1))
    if '--json' in args:
        print(json.dumps({'vagas': achadas, 'erros': erros}, ensure_ascii=False, indent=1))
        return 0
    print(f'{len(empresas)} fontes consultadas, {len(achadas)} vagas que casam com o perfil'
          + ('' if '--todas' in args else ' e são inéditas'))
    print('empresa | tipo | vaga | modo | login | link')
    for v in sorted(achadas, key=lambda v: (v['empresa'], v['title'])):
        print(f"{v['empresa']} | {v['tipo']} | {v['title'][:70]} | {v.get('modo', '')[:22]} | {v['login']} | {v['url']}")
    if erros:
        print('\nFontes com erro:')
        for err in erros:
            print(' ', err)
    return 0


if __name__ == '__main__':
    sys.exit(main())
