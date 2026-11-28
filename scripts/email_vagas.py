#!/usr/bin/env python3
"""Email diário com os links de vagas. Só monta o HTML; quem envia é o /diario, pelo Gmail MCP, só para o próprio candidato.

Uso (rodar da raiz do repo):
  python3 scripts/email_vagas.py [AAAA-MM-DD]            # grava rodadas/<data>/email-vagas.html e imprime assunto e resumo
  python3 scripts/email_vagas.py [AAAA-MM-DD] --marcar   # depois do envio: registra os links em diario/email-links.json

Entram: vagas `ranked` com score >= ranking.min_score (config/plus.json), sem gate FAIL, título acima do nível
nem anúncio velho (plus_config.ineligible_reason, o mesmo filtro do /apply-x4), e `held` vistas na data e ainda não enviadas
por email, convites abertos e candidaturas começadas que dependem do candidato (linhas do tracker mexidas na data).
Estágios ficam no email do /intern-apply (scripts/estagios.py).
As vagas novas saem agrupadas por tipo (kinds de config/plus.json, na ordem da config, com o rótulo kinds.<tipo>.label);
as vagas rápidas têm seção própria com o rótulo email.quick_jobs_label. A etiqueta do assunto é gmail.labels.daily_links.
CV padrão citado no email: o cv_pdf do primeiro setor de config/plus.json (ordem da config) que tem um.
O destinatário é candidate.notify_email (config/plus.json); sem ele o script para com uma mensagem clara.
Ajustes manuais opcionais em rodadas/<data>/email-avisos.json:
  {"<url>": {"aviso": "...", "cv": "...", "carta": "...", "pretensao": "...", "url": "<link melhor>"}}
"""
import datetime as dt
import html
import json
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

WS = pc.WS
ENVIADOS = WS / 'diario/email-links.json'
TAG = pc.gmail_label('daily_links')
FECHADOS = {'applied', 'rejected', 'closed', 'withdrawn', 'discarded', 'hired', 'offer_declined', 'no_response'}
PENDENTES = set(pc.PENDENTES)
CV_PADRAO = pc.cv_padrao()  # o cv_pdf do primeiro setor da config que tem um (determinístico)


def carregar(caminho, padrao):
    return json.loads(caminho.read_text(encoding='utf-8')) if caminho.exists() else padrao


def norm(url):
    return url.split('?utm_')[0].rstrip('/')


def nota_score(notas):
    m = re.search(r'score (?:final )?(\d+)', notas, re.I)
    return int(m.group(1)) if m else 0


def eh_estagio(r):
    """Linha do tracker que pertence ao quadro de estágios (email separado, /intern-apply)."""
    return '[batalhao:estagio-' in r['notes'] or bool(re.search(r'est[aá]gi|\bintern(ship)?\b', r['role'], re.I))


def eh_rapida(r):
    """Vaga rápida (CV padrão, fase 2c do /diario): seção própria no email, fora do funil da área."""
    return '[batalhao:rapidas]' in r['notes']


def e(texto):
    return html.escape(str(texto or '').replace('\u2014', '-').replace('\u2013', '-'))


def link(url, texto):
    return f'<a href="{html.escape(url, quote=True)}">{e(texto)}</a>'


def lista(itens, tag='ul'):
    return f'<{tag}>' + ''.join(f'<li>{i}</li>' for i in itens) + f'</{tag}>\n'


def montar(data):
    avisos = {norm(k): v for k, v in carregar(WS / f'rodadas/{data}/email-avisos.json', {}).items()}
    enviados = {u for u, dia in carregar(ENVIADOS, {}).items() if dia != data}
    todas = [r for r in pc.read_tracker() if not eh_estagio(r)]
    rows = [r for r in todas if not eh_rapida(r)]
    rapidas = [r for r in todas if eh_rapida(r) and r['date'] == data and r['status'] in PENDENTES | {'applied'}]
    status = {norm(r['url']): r['status'] for r in todas if r['url']}
    seen = carregar(WS / 'job_scraper/seen_jobs.json', {'seen': {}})['seen'].values()
    minimo = pc.min_score()
    hoje = [v for v in seen if v.get('first_seen') == data and v.get('url') and v.get('tipo') not in ('estagio', 'rapida')
            and status.get(norm(v['url'])) not in FECHADOS and norm(v['url']) not in enviados]
    dia = dt.date.fromisoformat(data)
    novas = sorted((v for v in hoje if v.get('status') == 'ranked' and (v.get('rank_score') or 0) >= minimo
                    and not pc.ineligible_reason(v, dia)),  # mesmo filtro do pool do /apply-x4
                   key=lambda v: -v['rank_score'])
    flags = [v for v in hoje if v.get('status') == 'held']
    convites = [c for c in carregar(WS / 'diario/convites.json', {'convites': []})['convites']
                if c['status'] == 'aberto' and c.get('tipo') != 'estagio']
    ddmm = dt.date.fromisoformat(data).strftime('%d/%m')
    urls_novas = {norm(v['url']) for v in novas}
    comecadas = sorted((r for r in rows if r['status'] in PENDENTES and norm(r['url']) not in urls_novas
                        and (r['date'] == data or f'{ddmm}: retomada' in r['notes'])),
                       key=lambda r: -nota_score(r['notes']))
    return avisos, novas, flags, convites, comecadas, rapidas


def corpo(data, avisos, novas, flags, convites, comecadas, rapidas):
    p = [f'<h2>{TAG}, {dt.date.fromisoformat(data).strftime("%d/%m/%Y")}</h2>\n']
    if convites:
        p.append('<h3>1. Convites abertos (fazer antes de tudo)</h3>\n')
        p.append(lista(f"{link(c['link'], c['empresa'])}: {e(c['etapa'])} (recebido {dt.date.fromisoformat(c['recebido']).strftime('%d/%m')})"
                       for c in sorted(convites, key=lambda c: c['recebido'], reverse=True)))
    p.append(f'<h3>2. Vagas novas para se candidatar ({len(novas)})</h3>\n')
    if CV_PADRAO:
        p.append(f'<p>CV padrão: {e(CV_PADRAO)}, salvo quando indicado.</p>\n')
    def item(v):
        a = avisos.get(norm(v['url']), {})
        partes = [f"<b>{v['rank_score']}</b> {link(v['url'], v['company'] + ': ' + v['title'])}"]
        for rotulo, campo in (('CV', 'cv'), ('Carta', 'carta'), ('Pretensão, se obrigatória', 'pretensao'), ('Cuidado', 'aviso')):
            if a.get(campo):
                partes.append(f'{rotulo}: {e(a[campo])}')
        return '<br>'.join(partes)

    por_tipo = {k: [] for k in pc.kind_ids()}
    for v in novas:
        por_tipo.setdefault(pc.kind_of(v.get('title')), []).append(v)
    grupos = [(k, vs) for k, vs in por_tipo.items() if vs]
    if not grupos:
        p.append(f'<p>Nenhuma vaga nova {pc.min_score()}+ hoje.</p>\n')
    for k, vs in grupos:
        if len(grupos) > 1:
            p.append(f'<p><b>{e(pc.kind_label(k))}</b></p>\n')
        p.append(lista((item(v) for v in vs), 'ol'))
    if comecadas:
        p.append('<h3>3. Já começadas, falta você terminar</h3>\n')
        p.append(lista(f"<b>{nota_score(r['notes']) or '-'}</b> {link(avisos.get(norm(r['url']), {}).get('url', r['url']), r['company'] + ': ' + r['role'])}: "
                       f"{e(avisos.get(norm(r['url']), {}).get('aviso', 'ver tracker'))}" for r in comecadas))
    if flags:
        p.append('<h3>4. Para conferir antes (não confirmadas)</h3>\n')
        p.append(lista(f"{link(v['url'], v['company'] + ': ' + v['title'])}: "
                       f"{e(avisos.get(norm(v['url']), {}).get('aviso') or textwrap.shorten(v.get('notes') or '', 110, placeholder=' ...'))}" for v in flags))
    if rapidas:
        p.append(f'<h3>5. {e(pc.quick_jobs_label())} (CV padrão)</h3>\n')
        p.append(lista(f"{'Enviada' if r['status'] == 'applied' else 'Falta você'}: {link(avisos.get(norm(r['url']), {}).get('url', r['url']), r['company'] + ': ' + r['role'])}"
                       + ('' if r['status'] == 'applied' else f". {e(avisos.get(norm(r['url']), {}).get('aviso', 'ver tracker'))}") for r in rapidas))
    p.append('<p>Score é aderência ao perfil, não chance de contratação. Quando enviar, avise para registrar no tracker.</p>')
    return ''.join(p)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('-')]
    data = args[0] if args else pc.today()
    partes = montar(data)
    _, novas, flags, convites, comecadas, _ = partes
    if '--marcar' in sys.argv:
        reg = carregar(ENVIADOS, {})
        for v in novas + flags:
            reg[norm(v['url'])] = data
        ENVIADOS.parent.mkdir(parents=True, exist_ok=True)
        ENVIADOS.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'{len(novas) + len(flags)} links marcados como enviados')
        return
    destinatario = pc.require_email('enviar o email de vagas')
    destino = WS / f'rodadas/{data}/email-vagas.html'
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(corpo(data, *partes), encoding='utf-8')
    print(f'Assunto: [{TAG}] {dt.date.fromisoformat(data).strftime("%d/%m/%Y")} | {len(novas)} vagas novas, {len(convites)} convites')
    print(f'{len(novas)} novas | {len(flags)} para conferir | {len(convites)} convites | {len(comecadas)} começadas | {destino}')
    print(f'Para: {destinatario}')


if __name__ == '__main__':
    main()
