#!/usr/bin/env python3
"""Email diário único: empregos e estágios no mesmo email, separados por categoria.
Só monta o HTML; quem envia é o /diario, pelo Gmail MCP, só para o próprio candidato (candidate.notify_email).

Uso (rodar da raiz do repo):
  python3 scripts/email_diario.py [AAAA-MM-DD] [--dias N]   # grava rodadas/<data>/email-diario.html; N = janela (padrão 2)
  python3 scripts/email_diario.py [AAAA-MM-DD] --marcar     # depois do envio: registra os links mostrados

Junta email_vagas.py, estagios.py e o monitor. NOVA = link que não saiu em nenhum email anterior (só em vagas, não nas começadas).
Categorias, nesta ordem: uma por tipo de vaga de config/plus.json (kinds, com o rótulo kinds.<tipo>.label, na ordem da
config), uma de vagas rápidas (email.quick_jobs_label) e uma de estágios por curso de config/estagios.json (sem esse
arquivo, uma só: "Estágios"). Uma vaga cai no tipo do setor citado nas notas do tracker ([batalhao:<setor>]) ou, sem
isso, no tipo que plus_config.kind_of dá ao título. Vagas com score >= ranking.min_score e sem gate FAIL, título acima do
nível ou excluído, nem anúncio velho (plus_config.ineligible_reason, o mesmo filtro do /apply-x4) entram em "para se candidatar".
A etiqueta do assunto é gmail.labels.daily_links.
Avisos por URL em rodadas/<data>/email-avisos.json e email-estagios-avisos.json (o dia mais novo vence):
  {"<url>": {"aviso", "cv", "carta", "pretensao", "url", "categoria", "omitir": true, "incluir": true}}
  incluir: começada de antes da janela que voltou a pedir decisão.
"""
import datetime as dt
import json
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import email_vagas as ev  # noqa: E402
import estagios as es  # noqa: E402
import plus_config as pc  # noqa: E402

WS, norm, e, link, lista = ev.WS, ev.norm, ev.e, ev.link, ev.lista
TAG = pc.gmail_label('daily_links')
E_GERAL = 'Estágios'
FECHADOS = ev.FECHADOS


def categoria_tipo(kind):
    """Categoria de um tipo de vaga: o rótulo kinds.<tipo>.label."""
    return pc.kind_label(kind)


def categoria_rapida():
    return pc.quick_jobs_label()


def categorias_emprego():
    """Categorias de emprego: uma por tipo (na ordem de kinds) e a de vagas rápidas, sem repetição."""
    out = []
    for nome in [categoria_tipo(k) for k in pc.kind_ids()] + [categoria_rapida()]:
        if nome not in out:
            out.append(nome)
    return out


def nome_estagio(curso):
    return f'Estágios de {curso}'


def categorias_estagio():
    return [nome_estagio(c) for c in es.cursos()] + [E_GERAL]


def categorias():
    out = categorias_emprego()
    return tuple(out + [c for c in categorias_estagio() if c not in out])


def categoria_estagio(titulo, curso=None):
    nomes = es.cursos()
    if curso:
        for c in nomes:
            if c in curso:
                return nome_estagio(c)
    for seg in (es.config(obrigatoria=False).get('segmentos') or {}).values():
        if seg.get('curso') in nomes and re.search(seg.get('titulo') or r'$^', titulo or '', re.I):
            return nome_estagio(seg['curso'])
    return E_GERAL


def categoria_linha(r):
    if ev.eh_estagio(r):
        return categoria_estagio(r['role'], es.curso_da_linha(r))
    if ev.eh_rapida(r):
        return categoria_rapida()
    sid = pc.sector_of_notes(r['notes'])
    if sid:
        return categoria_tipo(pc.sectors()[sid].get('kind'))
    return categoria_tipo(pc.kind_of(r['role']))


def categoria_vaga(v):
    if v.get('tipo') == 'estagio':
        return categoria_estagio(v['title'], v.get('curso'))
    if v.get('tipo') == 'rapida':
        return categoria_rapida()
    return categoria_tipo(pc.kind_of(v['title']))


def categoria_monitor(m):
    tipo = m.get('tipo') or pc.tipo_da_trilha(m['trilha'])  # estados antigos do monitor não guardam o tipo
    if tipo == 'estagio':
        return categoria_estagio(m['titulo'])
    if tipo == 'rapida':
        return categoria_rapida()
    if pc.canon_kind(tipo) in pc.kinds():
        return categoria_tipo(tipo)
    return categoria_tipo(pc.kind_of(m['titulo']))  # tipo que não está em kinds: o título decide


def montar(data, dias):
    hoje = dt.date.fromisoformat(data)
    janela = [(hoje - dt.timedelta(days=i)).isoformat() for i in range(dias)][::-1]
    avisos = {}
    for d in janela:
        for nome in ('email-estagios-avisos.json', 'email-avisos.json'):
            avisos.update({norm(k): v for k, v in ev.carregar(WS / f'rodadas/{d}/{nome}', {}).items()})
    antigos = {u for arq in (ev.ENVIADOS, es.ENVIADOS) for u in ev.carregar(arq, {})}
    rows = pc.read_tracker()
    status = {norm(r['url']): r['status'] for r in rows if r['url']}
    seen = list(ev.carregar(WS / 'job_scraper/seen_jobs.json', {'seen': {}})['seen'].values())
    cats = {c: {'terminar': [], 'novas': [], 'conferir': [], 'monitor': [], 'enviadas': []} for c in categorias()}

    def por(url, padrao):
        escolhida = avisos.get(norm(url), {}).get('categoria', padrao)
        return escolhida if escolhida in cats else padrao

    def omitir(url):
        return avisos.get(norm(url), {}).get('omitir')

    marcas = [dt.date.fromisoformat(d).strftime('%d/%m') + ': retomada' for d in janela]
    for r in rows:
        if omitir(r['url']) or not (r['date'] in janela or avisos.get(norm(r['url']), {}).get('incluir') or any(m in r['notes'] for m in marcas)):
            continue
        grupo = 'terminar' if r['status'] in ev.PENDENTES else 'enviadas' if r['status'] == 'applied' and r['date'] in janela else None
        if grupo:
            cats[por(r['url'], categoria_linha(r))][grupo].append(r)
    dia = dt.date.fromisoformat(max(janela))
    for v in seen:
        u = norm(v.get('url') or '')
        # quem já tem linha no tracker aparece em "terminar" ou "enviadas", nunca duas vezes
        if v.get('first_seen') not in janela or not u or u in status or omitir(u):
            continue
        minimo = es.R if v.get('tipo') == 'estagio' else pc.min_score()
        apta = v.get('status') == 'ranked' and (v.get('rank_score') or 0) >= minimo and not pc.ineligible_reason(v, dia)
        grupo = 'novas' if apta else 'conferir' if v.get('status') == 'held' else None
        if grupo:
            cats[por(u, categoria_vaga(v))][grupo].append(v)
    vistos = {norm(v.get('url') or '') for v in seen} | set(status)
    for m in ev.carregar(WS / 'output/monitor/novas.json', {}).values():
        if m['achada'][:10] in janela and norm(m['url']) not in vistos and not omitir(m['url']):
            cats[por(m['url'], categoria_monitor(m))]['monitor'].append(m)
    for c in cats.values():
        c['terminar'].sort(key=lambda r: -ev.nota_score(r['notes']))
        c['novas'].sort(key=lambda v: -v['rank_score'])
    convites = [c for c in ev.carregar(WS / 'diario/convites.json', {'convites': []})['convites'] if c['status'] == 'aberto']
    return avisos, antigos, cats, convites


def corpo(data, avisos, antigos, cats, convites):
    def a(url):
        return avisos.get(norm(url), {})

    def alvo(url, texto, score=None, comecada=False):
        nova = '' if comecada or norm(url) in antigos else '<b>[NOVA]</b> '
        return nova + (f'<b>{score}</b> ' if score else '') + link(a(url).get('url', url), texto)

    def detalhe(url, padrao=''):
        d = a(url)
        return ' | '.join(([f"CV: {e(d['cv'])}"] if d.get('cv') else []) + ([f"Carta: {e(d['carta'])}"] if d.get('carta') else [])
                          + ([f"Pretensão: {e(d['pretensao'])}"] if d.get('pretensao') else [])
                          + ([e(d['aviso'])] if d.get('aviso') else [e(padrao)] if padrao else []))

    def curto(t, n):
        return textwrap.shorten(re.sub(r'^(\s*\[[^\]]*\])+\s*', '', t or ''), n, placeholder=' ...')

    p = [f'<h2>Diário de vagas, {dt.date.fromisoformat(data).strftime("%d/%m/%Y")}</h2>\n<ul>']
    for nome, c in cats.items():
        if nome == E_GERAL and not any(c.values()):
            continue
        p.append(f"<li><b>{e(nome)}</b>: {len(c['novas'])} para se candidatar, {len(c['terminar'])} para terminar, "
                 f"{len(c['conferir']) + len(c['monitor'])} para conferir, {len(c['enviadas'])} já enviadas</li>")
    p.append('</ul>\n')
    if convites:
        p.append('<h3>Convites abertos (fazer antes de tudo)</h3>\n' + lista(
            f"{link(c['link'], c['empresa'])}{' (estágio)' if c.get('tipo') == 'estagio' else ''}: {e(c['etapa'])}"
            for c in sorted(convites, key=lambda c: c['recebido'], reverse=True)))
    for nome, c in cats.items():
        if not any(c.values()):
            continue
        p.append(f'<h3>{e(nome)}</h3>\n')
        if c['novas']:
            p.append('<p><b>Para você se candidatar</b></p>\n' + lista(
                (alvo(v['url'], f"{v['company']}: {v['title']}", v['rank_score']) + '<br>' + detalhe(v['url'], curto(v.get('notes'), 130)) for v in c['novas']), 'ol'))
        if c['terminar']:
            p.append('<p><b>Começadas, falta você terminar</b></p>\n' + lista(
                alvo(r['url'], f"{r['company']}: {r['role']}", ev.nota_score(r['notes']), True) + '<br>' + detalhe(r['url'], 'ver tracker') for r in c['terminar']))
        if c['conferir']:
            p.append('<p><b>Para conferir antes</b></p>\n' + lista(
                alvo(v['url'], f"{v['company']}: {v['title']}") + '<br>' + detalhe(v['url'], curto(v.get('notes'), 100)) for v in c['conferir']))
        if c['monitor']:
            p.append('<p><b>Achadas pelo monitor (só o título foi lido)</b></p>\n' + lista(
                alvo(m['url'], f"{m['empresa']}: {m['titulo']}") + '<br>' + detalhe(m['url'], ', '.join(x for x in (m['modo'], m['local'], m['escala'], m['salario']) if x)) for m in c['monitor']))
        if c['enviadas']:
            p.append('<p><b>Já enviadas (nada a fazer):</b> ' + '; '.join(e(f"{r['company']} ({r['role']})") for r in c['enviadas']) + '.</p>\n')
    p.append('<p>Score é aderência ao perfil, não chance de contratação. Quando enviar, avise para registrar no tracker.</p>')
    return ''.join(p)


def main():
    args = sys.argv[1:]
    dias = int(args[args.index('--dias') + 1]) if '--dias' in args else 2
    datas = [x for x in args if re.fullmatch(r'\d{4}-\d\d-\d\d', x)]
    data = datas[0] if datas else pc.today()
    partes = montar(data, dias)
    _, _, cats, convites = partes
    destino = WS / f'rodadas/{data}/email-diario.html'
    if '--marcar' in args:
        emprego = categorias_emprego()
        for arq, nomes in ((ev.ENVIADOS, emprego), (es.ENVIADOS, [c for c in categorias_estagio() if c not in emprego])):
            reg = ev.carregar(arq, {})
            for n in nomes:
                for x in cats[n]['novas'] + cats[n]['conferir'] + cats[n]['monitor'] + cats[n]['terminar']:
                    reg.setdefault(norm(x['url']), data)
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('links marcados')
        return
    destinatario = pc.require_email('enviar o email diário')
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(corpo(data, *partes), encoding='utf-8')
    soma = {g: sum(len(c[g]) for c in cats.values()) for g in ('novas', 'terminar', 'conferir', 'monitor', 'enviadas')}
    print(f'Assunto: [{TAG}] {dt.date.fromisoformat(data).strftime("%d/%m/%Y")} | empregos e estágios | '
          f'{soma["novas"]} para se candidatar, {soma["terminar"]} para terminar, {len(convites)} convites')
    for n, c in cats.items():
        print(n, {g: len(x) for g, x in c.items()})
    print(destino, destino.stat().st_size, 'bytes')
    print(f'Para: {destinatario}')


if __name__ == '__main__':
    main()
