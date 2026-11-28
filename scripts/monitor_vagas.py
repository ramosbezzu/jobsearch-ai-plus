#!/usr/bin/env python3
"""Monitor de vagas novas, sem IA. Só busca; não candidata, não escreve no tracker nem no seen_jobs.

Uso (rodar da raiz do repo):
  python3 scripts/monitor_vagas.py --ate "AAAA-MM-DD HH:MM" [--intervalo 90]   roda em ciclos até a hora e imprime o resumo
  python3 scripts/monitor_vagas.py --uma                                        um ciclo só
Saída: output/monitor/novas.json (estado) e output/monitor/novas-AAAA-MM-DD.md (lista por trilha, refeita a cada ciclo).
Fontes: Freehire (CLI) e busca pública da Gupy, sempre com batalhao.py pace. 403/429 desliga a fonte até o fim.

Trilhas padrão (monitor.trilhas null ou ausente em config/plus.json): uma por tipo de vaga de `kinds`, com o rótulo do
tipo como nome, e uma de estágios.
  - titulo: a title_regex do tipo; no tipo padrão (title_regex vazia) fica vazio, e título vazio quer dizer "aceita
    o título que plus_config.kind_of põe neste tipo" (o classificador de tipos decide).
  - consultas: as palavras do rótulo do tipo (plus_config.kind_terms: "Suporte, sistemas e implantacao" vira
    suporte, sistemas, implantacao), cada uma no Freehire (remoto e híbrido, país de geography.remote_must_reach)
    e na Gupy (remoto e híbrido). Para buscas mais finas, escreva as suas trilhas.
Trilhas próprias: config/plus.json, monitor.trilhas = {"<nome>": {...}} com as chaves
  tipo           um id de kinds, estagio ou rapida (sem ele: pelo nome, ver plus_config.tipo_da_trilha)
  titulo         regex que o título precisa casar (vazia: o classificador de tipos decide, como acima)
  excluir        regex de títulos descartados; troca a exclusão genérica (vaga exclusiva PcD ou afirmativa,
                 aprendiz, banco de talentos)
  excluir_texto  regex no texto do anúncio que descarta a vaga (ex.: superior completo|\\bcnh\\b)
  modos          lista de modos aceitos: remote, hybrid, onsite (sem a chave: todos)
  freehire       [[consulta, remote|hybrid|null, país|null], ...]
  gupy           [[consulta, remote|hybrid], ...]
Sempre valem, em toda trilha: gates.senior_title_regex (com gates.senior_titles_are_fail) e
gates.excluded_title_regex no título, portals.blocked_domains, geography.onsite_regions_regex para híbrido e
presencial e geography.remote_must_reach para remoto.
"""
import argparse
import base64
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batalhao as b  # noqa: E402
import plus_config as pc  # noqa: E402
from email_vagas import norm  # noqa: E402

WS = b.WS
DIR = WS / 'output/monitor'
ESTADO = DIR / 'novas.json'
CLI = ['bun', 'run', '.agents/skills/freehire-search/cli/src/cli.ts', 'search']
# Exclusão genérica de títulos (troque por trilha com `excluir`): vaga exclusiva PcD ou afirmativa, aprendiz, banco de
# talentos. Áreas e profissões fora do seu foco vão em gates.excluded_title_regex ou no `excluir` da trilha.
FORA = r'\bpcd\b|defici[eê]n|afirmativ|exclusiv\w+ para|aprendiz|banco de talentos|talent pool'
ESTAGIO = r'est[aá]gi|\bintern(ship)?\b'
MODOS = ('remote', 'hybrid')


def trilhas_padrao():
    """Uma trilha por tipo de kinds (nome = rótulo do tipo) e uma de estágios; ver o topo do arquivo."""
    pais = pc.country_code() or None
    padrao = pc.fallback_kind()
    out = {}
    for kid in pc.kind_ids():
        termos = pc.kind_terms(kid)
        out[pc.kind_label(kid)] = {
            'tipo': kid,
            'titulo': '' if kid == padrao else (pc.kinds()[kid].get('title_regex') or ''),
            'freehire': [(t, m, pais) for t in termos for m in MODOS],
            'gupy': [(t, m) for t in termos for m in MODOS]}
    out['Estágios'] = {'tipo': 'estagio', 'titulo': ESTAGIO,
                       'freehire': [('estágio', m, pais) for m in MODOS], 'gupy': [('estágio', m) for m in MODOS]}
    return out


def trilhas():
    """Trilhas efetivas: monitor.trilhas de config/plus.json (se houver) ou as padrão; cada uma com `tipo` preenchido."""
    custom = pc.section('monitor').get('trilhas')
    if not custom:
        return trilhas_padrao()
    if not isinstance(custom, dict):
        pc.die('monitor.trilhas em config/plus.json precisa ser null ou um objeto {"<nome>": {...}} (veja o topo de '
               'scripts/monitor_vagas.py).')
    out = {}
    for nome, cfg in custom.items():
        if str(nome).startswith('_') or not isinstance(cfg, dict):
            continue
        item = dict(cfg)
        item['tipo'] = cfg.get('tipo') or pc.tipo_da_trilha(nome)
        item['freehire'] = [tuple(x) + (None,) * (3 - len(x)) for x in cfg.get('freehire') or []]
        item['gupy'] = [tuple(x) for x in cfg.get('gupy') or []]
        out[nome] = item
    return out


def _casa(pattern, texto, chave):
    return pc.matches(pc.rx(pattern, chave), texto)


def log(msg):
    print(f'{pc.now_naive():%H:%M:%S} {msg}', file=sys.stderr, flush=True)


def pace(url):
    cmd = [sys.executable, str(Path(__file__).resolve().parent / 'batalhao.py'), 'pace', 'monitor', url]
    return subprocess.run(cmd, cwd=WS, capture_output=True, text=True).returncode == 0


def freehire(q, modo, pais, desligadas):
    if 'freehire' in desligadas or not pace('https://freehire.me'):
        return []
    cmd = CLI + ['-q', q, '--jobage', '2', '--limit', '50', '--format', 'json'] + (['--country', pais] if pais else []) + (['--remote', modo] if modo else [])
    try:
        with tempfile.TemporaryFile('w+', encoding='utf-8') as saida:  # em pipe a CLI corta a saída grande
            subprocess.run(cmd, cwd=WS, stdout=saida, stderr=subprocess.DEVNULL, timeout=90)
            saida.seek(0)
            dados = json.load(saida)
        return [{'empresa': v.get('company'), 'titulo': v.get('title'), 'local': v.get('location') or '', 'modo': v.get('work_mode') or '', 'paises': v.get('countries') or [],
                 'regioes': v.get('regions') or [], 'data': (v.get('date') or '')[:10], 'url': v.get('url'), 'texto': v.get('description') or ''} for v in dados['results']]
    except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError) as e:
        log(f'freehire {q}: {type(e).__name__}')
        return []


def url_gupy(url):
    m = re.match(r'(https://[^/]+)/job/([\w=-]+)', url or '')
    try:
        return f"{m.group(1)}/jobs/{json.loads(base64.urlsafe_b64decode(m.group(2) + '==='))['jobId']}" if m else url
    except (ValueError, KeyError):
        return url


def gupy(q, modo, desligadas):
    url = 'https://portal.gupy.io/api/job-search/jobs?' + urllib.parse.urlencode({'jobName': q, 'workplaceType': modo, 'limit': 100, 'offset': 0})
    if 'gupy' in desligadas or not pace(url):
        return []
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            desligadas.add('gupy')
            log(f'gupy {e.code}: fonte desligada')
        return []
    except (OSError, json.JSONDecodeError) as e:
        log(f'gupy {q}: {type(e).__name__}')
        return []
    return [{'empresa': v.get('careerPageName'), 'titulo': v.get('name'), 'local': f"{v.get('city') or ''} {v.get('state') or ''}".strip(), 'modo': modo, 'paises': ['br'],
             'regioes': [], 'data': (v.get('publishedDate') or '')[:10], 'url': url_gupy((v.get('jobUrl') or '').split('?')[0]), 'texto': v.get('description') or ''} for v in d.get('data', [])]


def alcanca_pais(v):
    """O anúncio remoto alcança o país do candidato (geography.remote_must_reach) ou é global/latam."""
    paises = pc.remote_countries()
    return (not v['paises'] or any(str(p).lower() in paises for p in v['paises'])
            or any(re.search(r'latam|global|none', str(x), re.I) for x in v['regioes']))


def serve(v, trilha, cfg, desde):
    t = v['titulo'] or ''
    tipo = cfg.get('tipo') or ''
    titulo = (cfg.get('titulo') or '').strip()
    if not v['url'] or v['data'] < desde:
        return False
    if titulo:
        if not _casa(titulo, t, f'monitor.trilhas.{trilha}.titulo'):
            return False
    elif pc.canon_kind(tipo) in pc.kinds() and pc.kind_of(t) != pc.canon_kind(tipo):
        return False  # título vazio: o classificador de tipos (kinds) decide
    if pc.is_senior_title(t) or pc.is_excluded_title(t) or _casa(cfg.get('excluir') or FORA, t, f'monitor.trilhas.{trilha}.excluir'):
        return False
    if cfg.get('excluir_texto') and _casa(cfg['excluir_texto'], v.get('texto') or '', f'monitor.trilhas.{trilha}.excluir_texto'):
        return False
    if cfg.get('modos') and (v['modo'] or 'onsite') not in cfg['modos']:
        return False
    if any(p in v['url'] for p in (*pc.blocked_domains(), 'jobleads.', 'whatjobs.', 'jobbol.')):
        return False
    if tipo != 'estagio' and re.search(ESTAGIO, t, re.I):
        return False
    if v['modo'] == 'remote':
        return alcanca_pais(v)
    return pc.in_region(v['local'], include_remote=False)


def conhecidas():
    urls = {norm(v.get('url') or '') for v in json.loads(b.SEEN.read_text(encoding='utf-8'))['seen'].values()} if b.SEEN.exists() else set()
    chaves = set()
    for r in b.tracker_rows():
        urls.add(norm(r['url'] or ''))
        chaves.add((b.norm(r['company']), b.norm(r['role'])))
    return urls, chaves


def ciclo(estado, desligadas, desde):
    urls, chaves = conhecidas()
    vistas = {norm(u) for u in estado}
    vistas_chave = {(b.norm(v['empresa']), b.norm(v['titulo'])) for v in estado.values()}
    novas = 0
    todas = trilhas()
    for trilha, cfg in todas.items():
        achados = [v for q, m, p in cfg['freehire'] for v in freehire(q, m, p, desligadas)] + [v for q, m in cfg['gupy'] for v in gupy(q, m, desligadas)]
        for v in achados:
            if not serve(v, trilha, cfg, desde):
                continue
            u, k = norm(v['url']), (b.norm(v['empresa']), b.norm(v['titulo']))
            if u in urls or u in vistas or k in chaves or k in vistas_chave:
                continue
            m = re.search(r'R\$\s?[\d.]{4,7}', v['texto'])
            esc = re.search(r'escala\s*(?:de\s*)?(\d{1,2}\s?x\s?\d{1,2})', v['texto'], re.I)  # escala de trabalho, se o anúncio disser
            estado[u] = {'trilha': trilha, 'tipo': cfg.get('tipo'), 'empresa': v['empresa'], 'titulo': v['titulo'], 'local': v['local'], 'modo': v['modo'], 'data': v['data'], 'url': u,
                         'salario': m.group(0) if m else '', 'escala': esc.group(1) if esc else '', 'achada': f'{pc.now_naive():%Y-%m-%d %H:%M}'}
            vistas.add(u)
            vistas_chave.add(k)
            novas += 1
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix('.tmp')
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    tmp.replace(ESTADO)
    linhas = [f'# Vagas novas do monitor, {pc.today()} (só filtro automático, anúncio não lido)', '']
    for trilha in todas:
        l = sorted((v for v in estado.values() if v['trilha'] == trilha), key=lambda v: (v['data'], v['achada']), reverse=True)
        linhas += [f'## {trilha} ({len(l)})'] + [f"- {v['data'][5:]} {v['empresa']}: {v['titulo']} | {v['modo'] or 'presencial'} {v['local'][:30]} {v['escala']} {v['salario']} | {v['url']}" for v in l] + ['']
    (DIR / f'novas-{pc.today()}.md').write_text('\n'.join(linhas), encoding='utf-8')
    return novas


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--ate')
    p.add_argument('--intervalo', type=int, default=90)
    p.add_argument('--uma', action='store_true')
    a = p.parse_args()
    estado = json.loads(ESTADO.read_text(encoding='utf-8')) if ESTADO.exists() else {}
    desligadas, fim, n, total = set(), dt.datetime.fromisoformat(a.ate) if a.ate else None, 0, 0
    desde = (pc.today_date() - dt.timedelta(days=1)).isoformat()
    while True:
        inicio = pc.now_naive()
        try:
            novas = ciclo(estado, desligadas, desde)
            n, total = n + 1, total + novas
            log(f'ciclo {n}: {novas} novas, {len(estado)} no total')
        except Exception as e:  # um ciclo com erro não derruba a noite
            log(f'ciclo com erro: {type(e).__name__}: {e}')
        prox = inicio + dt.timedelta(minutes=a.intervalo)
        if a.uma or not fim or prox > fim:
            break
        time.sleep(max(60, (prox - pc.now_naive()).total_seconds()))
    print(f'Monitor: {n} ciclos, {total} novas. ' + ' | '.join(f"{t}: {sum(v['trilha'] == t for v in estado.values())}" for t in trilhas())
          + (f" | fontes desligadas: {', '.join(desligadas)}" if desligadas else ''))


if __name__ == '__main__':
    main()
