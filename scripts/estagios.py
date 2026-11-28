#!/usr/bin/env python3
"""Apoio do /intern-apply: sementes de estágio por segmento, registro das avaliadas e email-resumo.

Uso (rodar da raiz do repo):
  estagios.py pool                          busca no Freehire (remoto Brasil e híbrido na sua região) e grava
                                            output/intern-apply/<data>/pool.json, dividido por segmento
  estagios.py juntar [AAAA-MM-DD]           junta output/batalhao/estagio-*/avaliadas-<data>.json no seen_jobs (tipo=estagio)
  estagios.py email [AAAA-MM-DD]            grava rodadas/<data>/email-estagios.html e imprime o assunto
  estagios.py email [AAAA-MM-DD] --marcar   depois do envio: registra os links em diario/email-links-estagios.json

Config (cursos em andamento e segmentos de estágio): config/estagios.json (cópia sua, fora do git). Se só existir
config/estagios.example.json, o script o usa e avisa para copiá-lo e editar. Esquema:
  {"cursos": {"<curso>": {...}}, "modos": ["remote", "hybrid"], "dias": 21,
   "cidade": "<cidade>" (opcional: filtra a busca híbrida genérica por cidade; sem ela, só a região da config),
   "excluir_titulo_regex": "regex opcional de áreas fora do seu foco (soma-se à exclusão genérica)",
   "segmentos": {"estagio-<id>": {"curso": "<curso>", "titulo": "regex do título", "queries": ["..."], ...}}}
Os ids dos segmentos começam com `estagio-` (é o que aparece em [batalhao:estagio-<id>] nas notas do tracker).
A região do híbrido vem de geography.onsite_regions_regex, o país da busca de geography.remote_must_reach e o score
mínimo de ranking.internship_min_score (config/plus.json). A etiqueta do assunto é gmail.labels.internship_links.
Só monta o email; quem envia é o comando. O destinatário é candidate.notify_email.
Ajustes manuais opcionais em rodadas/<data>/email-estagios-avisos.json, no formato do email_vagas.py.
"""
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batalhao as b  # noqa: E402
import plus_config as pc  # noqa: E402
from email_vagas import PENDENTES, FECHADOS, carregar, e, link, lista, norm, nota_score, eh_estagio  # noqa: E402

WS = b.WS
CONFIG_FILE = WS / 'config/estagios.json'
CONFIG_EXEMPLO = WS / 'config/estagios.example.json'
ENVIADOS = WS / 'diario/email-links-estagios.json'
TAG = pc.gmail_label('internship_links')
R = pc.internship_min_score()
CLI = ['bun', 'run', '.agents/skills/freehire-search/cli/src/cli.ts', 'search']
EH = re.compile(r'est[aá]gi|\bintern(ship)?\b', re.I)
# Exclusão genérica, para qualquer curso: estágio de ensino médio ou técnico, aprendiz, trainee, pós-graduação,
# vaga exclusiva (afirmativa) e banco de talentos.
FORA_BASE = (r'ensino m[eé]dio|n[ií]vel m[eé]dio|t[eé]cnico em|n[ií]vel t[eé]cnico|aprendiz|\btrainee|p[oó]s[- ]gradua|'
             r'exclusiv\w+ para|vaga afirmativa|banco de talentos|talent (bank|pool)')
# Áreas fora do SEU foco vão em config/estagios.json, chave excluir_titulo_regex (somada à exclusão acima). Exemplo
# para quem cursa uma área de tecnologia ou negócios:
#   "excluir_titulo_regex": "direito|jur[ií]dic|psicolog|enferm|nutri[cç]|fisio|odonto|veterin|medicina|arquitet"
PROIBIDOS = pc.blocked_domains()

_CONFIG = {}


def config(obrigatoria=True):
    """Conteúdo de config/estagios.json. Não obrigatória (email diário, filtros): sem o arquivo, {} (quem não usa
    estágios não vê categorias do exemplo). Obrigatória (/intern-apply): cai no exemplo com aviso, ou erro claro."""
    if CONFIG_FILE.is_file():
        origem = CONFIG_FILE
    elif not obrigatoria:
        return {}
    elif CONFIG_EXEMPLO.is_file():
        origem = CONFIG_EXEMPLO
    else:
        pc.die('config/estagios.json não encontrado. Copie config/estagios.example.json para config/estagios.json e edite com os seus cursos.')
    carimbo = (str(origem), origem.stat().st_mtime_ns, origem.stat().st_size)
    if carimbo not in _CONFIG:
        try:
            _CONFIG.clear()
            _CONFIG[carimbo] = json.loads(origem.read_text(encoding='utf-8'))
        except ValueError as exc:
            pc.die(f'{origem.name} inválido ({exc}).')
    if origem is CONFIG_EXEMPLO and obrigatoria:
        print('AVISO: config/estagios.json não existe; usando config/estagios.example.json. '
              'Copie (cp config/estagios.example.json config/estagios.json) e edite com os seus cursos.', file=sys.stderr)
    return _CONFIG[carimbo]


def exigir(cfg, chaves):
    faltam = [k for k in chaves if k not in cfg]
    if faltam:
        pc.die(f"config/estagios.json sem as chaves {', '.join(faltam)}. Veja o esquema no topo de scripts/estagios.py.")


def cursos():
    """Nomes dos cursos configurados (lista; vazia se não há config)."""
    raw = config(obrigatoria=False).get('cursos') or {}
    return list(raw)


def fora_titulo():
    """Títulos descartados: a exclusão genérica (FORA_BASE) mais excluir_titulo_regex de config/estagios.json."""
    extra = (config(obrigatoria=False).get('excluir_titulo_regex') or '').strip()
    return pc.rx(FORA_BASE + (f'|(?:{extra})' if extra else ''), 'estagios.json: excluir_titulo_regex')


def cmd_pool():
    cfg = config()
    exigir(cfg, ('segmentos', 'modos', 'dias'))
    hoje = b.today()
    destino = WS / f'output/intern-apply/{hoje}'
    destino.mkdir(parents=True, exist_ok=True)
    fora, local = fora_titulo(), pc.region_rx(include_remote=False)
    cidade = (cfg.get('cidade') or '').strip()
    pais = pc.country_code()
    brutos, buscas, falhas = {}, 0, []
    gerais = ['estágio', 'estagiário', 'internship']
    for q in gerais + [q for s in cfg['segmentos'].values() for q in s['queries']]:
        for modo in cfg['modos']:
            b.cmd_pace('estagio-busca', 'https://freehire.me')
            cmd = CLI + ['-q', q] + (['--country', pais] if pais else []) + ['--remote', modo, '--jobage', str(cfg['dias']),
                                                                          '--limit', '50', '--no-description', '--format', 'json']
            if modo == 'hybrid' and cidade and q in gerais:
                cmd += ['--city', cidade]
            r = subprocess.run(cmd, cwd=WS, capture_output=True, text=True, timeout=90)
            buscas += 1
            try:
                achados = json.loads(r.stdout)['results']
            except (json.JSONDecodeError, KeyError):
                falhas.append(f'{q}/{modo}: {(r.stderr or r.stdout)[:120]}')
                continue
            for v in achados:
                brutos[v['id']] = v
    vistos = {norm(v.get('url') or '') for v in carregar(b.SEEN, {'seen': {}})['seen'].values()}
    claims = b.load_claims()
    rows = b.tracker_rows()
    pool = {s: [] for s in cfg['segmentos']}
    num = {'buscas': buscas, 'brutas': len(brutos), 'nao_estagio': 0, 'fora': 0, 'local': 0, 'vistas': 0, 'sem_segmento': 0}
    unicos = set()
    for v in sorted(brutos.values(), key=lambda v: v.get('date') or '', reverse=True):
        titulo, url = v['title'], v['url'].split('?utm_')[0].replace('&utm_source=freehire.me', '')
        if not EH.search(titulo):
            num['nao_estagio'] += 1
        elif pc.matches(fora, titulo) or any(p in url for p in PROIBIDOS):
            num['fora'] += 1
        elif v['work_mode'] == 'hybrid' and not local.search(pc.fold(v.get('location') or '')):
            num['local'] += 1
        elif norm(url) in vistos or b.duplicate_reason(v['company'], titulo, url, claims, 'pool', rows) \
                or (b.norm(v['company']), b.norm(titulo)) in unicos:
            num['vistas'] += 1
        else:
            unicos.add((b.norm(v['company']), b.norm(titulo)))
            for seg, scfg in cfg['segmentos'].items():
                if re.search(scfg['titulo'], titulo, re.I):
                    pool[seg].append({'empresa': v['company'], 'titulo': titulo, 'local': v.get('location'), 'modo': v['work_mode'],
                                      'publicada': (v.get('date') or '')[:10], 'url': url, 'freehire': v['id']})
                    break
            else:
                num['sem_segmento'] += 1
    (destino / 'pool.json').write_text(json.dumps(pool, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(num, ensure_ascii=False), {s: len(x) for s, x in pool.items()}, 'falhas:', falhas or 'nenhuma')


def cmd_juntar(data):
    cfg = config()
    exigir(cfg, ('segmentos',))
    novas = 0
    with b.locked():
        dados = json.loads(b.SEEN.read_text(encoding='utf-8')) if b.SEEN.exists() else {'seen': {}}
        urls = {norm(v.get('url') or '') for v in dados['seen'].values()}
        for arq in sorted((WS / 'output/batalhao').glob(f'estagio-*/avaliadas-{data}.json')):
            seg = arq.parent.name
            for k, v in json.loads(arq.read_text(encoding='utf-8')).items():
                if k in dados['seen'] or norm(v.get('url') or '') in urls:
                    continue
                v.update(first_seen=data, tipo='estagio', segmento=seg, curso=v.get('curso') or cfg['segmentos'].get(seg, {}).get('curso'))
                dados['seen'][k] = v
                urls.add(norm(v.get('url') or ''))
                novas += 1
        b.SEEN.parent.mkdir(parents=True, exist_ok=True)
        tmp = b.SEEN.with_suffix('.tmp')
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        tmp.replace(b.SEEN)
    print(f'{novas} estágios novos no seen_jobs')


def curso_da_linha(r):
    m = re.search(r'\[batalhao:(estagio-[\w-]+)\]', r['notes'])
    return config(obrigatoria=False).get('segmentos', {}).get(m.group(1), {}).get('curso') if m else None


def montar(data):
    avisos = {norm(k): v for k, v in carregar(WS / f'rodadas/{data}/email-estagios-avisos.json', {}).items()}
    enviados = {u for u, dia in carregar(ENVIADOS, {}).items() if dia != data}
    rows = [r for r in b.tracker_rows() if eh_estagio(r)]
    status = {norm(r['url']): r['status'] for r in rows if r['url']}
    seen = [v for v in carregar(b.SEEN, {'seen': {}})['seen'].values()
            if v.get('tipo') == 'estagio' and v.get('first_seen') == data and v.get('url')
            and norm(v['url']) not in status and norm(v['url']) not in enviados]
    ok = sorted((v for v in seen if v.get('status') == 'ranked' and (v.get('rank_score') or 0) >= R), key=lambda v: -v['rank_score'])
    conferir = [v for v in seen if v.get('status') == 'held']
    ddmm = dt.date.fromisoformat(data).strftime('%d/%m')
    terminar = sorted((r for r in rows if r['status'] in PENDENTES and (r['date'] == data or f'{ddmm}: retomada' in r['notes'])),
                      key=lambda r: -nota_score(r['notes']))
    enviadas = [r for r in rows if r['status'] == 'applied' and r['date'] == data]
    convites = [c for c in carregar(WS / 'diario/convites.json', {'convites': []})['convites']
                if c['status'] == 'aberto' and c.get('tipo') == 'estagio']
    return avisos, rows, convites, terminar, ok, conferir, enviadas


def corpo(data, avisos, rows, convites, terminar, ok, conferir, enviadas):
    def detalhe(url, padrao=''):
        a = avisos.get(norm(url), {})
        return '<br>'.join(f'{r}: {e(a[c])}' for r, c in (('CV', 'cv'), ('Carta', 'carta'), ('Bolsa pretendida, se obrigatória', 'pretensao'),
                                                          ('Situação', 'aviso')) if a.get(c)) or e(padrao)

    def alvo(url):
        return avisos.get(norm(url), {}).get('url', url)

    cont = {k: sum(r['status'] in s for r in rows) for k, s in
            (('enviados', {'applied'}), ('falta terminar', PENDENTES), ('encerrados', FECHADOS - {'applied'}))}
    cont['em entrevista ou etapa'] = sum(r['status'].startswith(('interview', 'offer')) and r['status'] != 'offer_declined' for r in rows)
    p = [f'<h2>{TAG}, {dt.date.fromisoformat(data).strftime("%d/%m/%Y")}</h2>\n<p>Quadro de estágios (total): '
         + ' | '.join(f'<b>{n}</b> {k}' for k, n in cont.items()) + f'. Hoje: <b>{len(enviadas)}</b> enviados pelo batalhão ou por você.</p>\n']
    if convites:
        p.append('<h3>Convites abertos (fazer antes de tudo)</h3>\n' + lista(
            f"{link(c['link'], c['empresa'])}: {e(c['etapa'])}" for c in convites))
    nomes = cursos()

    def curso_da_vaga(v):  # "SI e Administração" cai no primeiro curso citado; antes sumia do email
        return next((k for k in nomes if k in (v.get('curso') or '')), None)

    for curso in nomes + [None]:
        t = [r for r in terminar if curso_da_linha(r) == curso]
        o = [v for v in ok if curso_da_vaga(v) == curso]
        c = [v for v in conferir if curso_da_vaga(v) == curso]
        if not (t or o or c):
            continue
        p.append(f'<h3>{e(curso or "Curso não informado")}</h3>\n')
        if t:
            p.append('<p><b>Começados, falta você terminar</b></p>\n' + lista(
                f"<b>{nota_score(r['notes']) or '-'}</b> {link(alvo(r['url']), r['company'] + ': ' + r['role'])}<br>{detalhe(r['url'], 'ver tracker')}" for r in t))
        if o:
            p.append('<p><b>Para você se candidatar</b></p>\n' + lista(
                (f"<b>{v['rank_score']}</b> {link(alvo(v['url']), v['company'] + ': ' + v['title'])}<br>{detalhe(v['url'], v.get('notes', '')[:160])}" for v in o), 'ol'))
        if c:
            p.append('<p><b>Para conferir antes</b></p>\n' + lista(
                f"{link(alvo(v['url']), v['company'] + ': ' + v['title'])}<br>{detalhe(v['url'], v.get('notes', '')[:140])}" for v in c))
    if enviadas:
        p.append('<h3>Já enviados hoje (nada a fazer)</h3>\n' + lista(link(r['url'], r['company'] + ': ' + r['role']) for r in enviadas))
    p.append('<p>Score é aderência ao perfil, não chance de contratação. Quando enviar, avise para registrar no tracker.</p>')
    return ''.join(p)


def cmd_email(data, marcar):
    partes = montar(data)
    _, _, convites, terminar, ok, conferir, enviadas = partes
    if marcar:
        reg = carregar(ENVIADOS, {})
        reg.update({norm(v['url']): data for v in ok + conferir})
        ENVIADOS.parent.mkdir(parents=True, exist_ok=True)
        ENVIADOS.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'{len(ok) + len(conferir)} links marcados como enviados')
        return
    destinatario = pc.require_email('enviar o email de estágios')
    destino = WS / f'rodadas/{data}/email-estagios.html'
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(corpo(data, *partes), encoding='utf-8')
    print(f'Assunto: [{TAG}] {dt.date.fromisoformat(data).strftime("%d/%m/%Y")} | {len(ok) + len(terminar)} para você, {len(enviadas)} já enviados')
    print(f'{len(terminar)} começados | {len(ok)} para se candidatar | {len(conferir)} conferir | {len(convites)} convites | {destino}')
    print(f'Para: {destinatario}')


def main(args):
    datas = [a for a in args[1:] if not a.startswith('-')]
    data = datas[0] if datas else b.today()
    if not args or args[0] not in ('pool', 'juntar', 'email'):
        print(__doc__)
        return 1
    if args[0] == 'pool':
        cmd_pool()
    elif args[0] == 'juntar':
        cmd_juntar(data)
    else:
        cmd_email(data, '--marcar' in args)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
