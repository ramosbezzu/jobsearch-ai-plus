#!/usr/bin/env python3
"""Lembrete diário: o que ainda depende do candidato para virar candidatura enviada.

Monta o HTML com: convites abertos (diario/convites.json), vagas com prazo perto e as candidaturas
incompletas de nota alta do tracker (blocked_portal, awaiting_user, drafted), com link e o que falta.
Não envia nada: quem envia é scripts/lembrete_8h.sh, pelo Claude headless e o Gmail MCP, só para candidate.notify_email.

Uso (rodar da raiz do repo):
  python3 scripts/lembrete_vagas.py [--min 80] [--data AAAA-MM-DD]
  -> grava rodadas/<data>/lembrete-8h.html e imprime o assunto na primeira linha da saída
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

RAIZ = pc.WS
CONVITES = RAIZ / 'diario' / 'convites.json'
PENDENTES = tuple(pc.PENDENTES)
ESTAGIO = re.compile(r'est[aá]gi|intern|trainee|programa de est', re.I)
FALTA = [
    (re.compile(r'turnstile|captcha|cloudflare', re.I), 'só o CAPTCHA'),
    (re.compile(r'c[oó]digo (de verifica|de 8|enviado)|verification code', re.I), 'código que chega no seu email'),
    (re.compile(r'(portal|formul[aá]rio|question[aá]rio).{0,80}(quebrad|defeito|com erro|fora do ar)', re.I),
     'formulário do portal com defeito (tentar de novo)'),
    (re.compile(r's[oó] (aceita|pelo|via) linkedin|easy apply|candidatura simplificada|apply with linkedin', re.I), 'candidatura pelo LinkedIn'),
    (re.compile(r'pretens|sal[aá]rio', re.I), 'pretensão ou pergunta de salário'),
    (re.compile(r'question[aá]rio|dissertativ|perguntas? abertas', re.I), 'questionário ou respostas escritas'),
    (re.compile(r'(exige|pede|precisa de|falta) (login|cadastro|conta)', re.I), 'login ou cadastro no portal'),
]
FRASES = [
    'Uma candidatura terminada hoje vale mais que dez abertas.',
    'Se já teve entrevista, é sinal de que o CV está funcionando.',
    'Escolha só as três primeiras da lista. Três já é um bom dia.',
    'Cada CAPTCHA resolvido é uma vaga a mais no funil.',
    'Processo seletivo é volume e constância. Você já está no meio dele.',
    'Não precisa ser tudo hoje. Precisa ser alguma coisa hoje.',
]


def nota(notes):
    v = [int(x) for x in re.findall(r'(?:[Ss]core|[Rr]ank|fit|nota)[^0-9]{0,12}(\d{2,3})', notes) if 40 <= int(x) <= 110]
    return max(v) if v else 0


def prazo(notes, hoje):
    """Primeiro 'prazo dd/mm' ou 'até dd/mm' citado nas notas, se ainda não passou."""
    for m in re.finditer(r'(?:prazo|at[eé]|inscri[cç][oõ]es at[eé])\s*(\d{1,2})/(\d{1,2})', notes, re.I):
        d, mth = int(m.group(1)), int(m.group(2))
        for ano in (hoje.year, hoje.year + 1):
            try:
                p = dt.date(ano, mth, d)
            except ValueError:
                break
            if p >= hoje:
                return p
    return None


def falta(notes):
    m = re.search(r'Falta(?: [^:|]{0,30})?:\s*([^|]{10,160})', notes)
    if m:
        return m.group(1).strip().rstrip('.').split('. ')[0]
    cauda = notes.split(' | ')[-1][-600:]
    for rx, txt in FALTA:
        if rx.search(cauda):
            return txt
    return 'abrir o link e terminar'


def a(url, txt='ver vaga'):
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(txt)}</a>'


def main():
    ap = argparse.ArgumentParser()
    rk = pc.section('ranking')
    ap.add_argument('--min', type=int, default=int(rk.get('reminder_min_score', 80)),
                    help='score mínimo para lembrar (ranking.reminder_min_score)')
    ap.add_argument('--data', default=pc.today())
    o = ap.parse_args()
    hoje = dt.date.fromisoformat(o.data)

    pend = []
    for x in pc.read_tracker():
        if x['status'] not in PENDENTES:
            continue
        n = nota(x['notes'])
        p = prazo(x['notes'], hoje)
        urgente = p and (p - hoje).days <= int(rk.get('reminder_urgent_days', 5)) and n >= int(rk.get('reminder_urgent_min_score', 70))
        if n >= o.min or urgente:
            pend.append((n, p, x))
    pend.sort(key=lambda t: (-t[0], t[2]['date']))
    urgentes = sorted([t for t in pend if t[1] and (t[1] - hoje).days <= 5], key=lambda t: t[1])

    conv = []
    try:
        dados = json.loads(CONVITES.read_text(encoding='utf-8'))
        for c in dados.get('convites', []):
            if c.get('status') != 'aberto':
                continue
            rec = dt.date.fromisoformat(c['recebido'])
            pz = dt.date.fromisoformat(c['prazo']) if c.get('prazo') else rec + dt.timedelta(days=3)
            conv.append((pz, c))
        conv.sort(key=lambda t: t[0])
    except (OSError, ValueError, KeyError):
        pass

    def item(n, p, x):
        extra = f' <b>(prazo {p:%d/%m})</b>' if p else ''
        return (f'<li><b>{n} | {html.escape(x["company"])}</b>, {html.escape(x["role"])}{extra} '
                f'({a(x["url"])}): {html.escape(falta(x["notes"]))}</li>')

    emp = [t for t in pend if not ESTAGIO.search(t[2]['role'])]
    est = [t for t in pend if ESTAGIO.search(t[2]['role'])]
    frase = FRASES[hoje.toordinal() % len(FRASES)]
    quem = pc.section('candidate').get('first_name') or ''

    h = [f'<p>Bom dia{", " + html.escape(quem) if quem else ""}. {html.escape(frase)}</p>']
    h.append(f'<p>Hoje há <b>{len(pend)}</b> candidaturas incompletas com nota {o.min}+ '
             f'({len(emp)} empregos, {len(est)} estágios) e <b>{len(conv)}</b> convites abertos.</p>')
    if conv:
        h.append('<h3>1. Convites abertos (fazer antes de tudo)</h3><ul>')
        for pz, c in conv:
            d = (pz - hoje).days
            sit = f'ATRASADO {-d}d' if d < 0 else ('VENCE HOJE' if d == 0 else f'faltam {d}d')
            h.append(f'<li><b>[{sit}] {html.escape(c["empresa"])}</b>, {html.escape(c["vaga"])}: '
                     f'{html.escape(c["etapa"])} ({a(c["link"], "abrir email")})</li>')
        h.append('</ul>')
    if urgentes:
        h.append('<h3>2. Prazo nos próximos 5 dias</h3><ul>')
        h += [item(*t) for t in urgentes]
        h.append('</ul>')
    rapidas = [t for t in emp + est if falta(t[2]['notes']) == 'só o CAPTCHA'][:5]
    if rapidas:
        h.append('<h3>3. Rápidas (só falta o CAPTCHA)</h3><ul>')
        h += [item(*t) for t in rapidas]
        h.append('</ul>')
    h.append(f'<h3>4. Empregos {o.min}+ incompletos</h3><ul>')
    h += [item(*t) for t in emp] or ['<li>nenhum</li>']
    h.append(f'</ul><h3>5. Estágios {o.min}+ incompletos</h3><ul>')
    h += [item(*t) for t in est] or ['<li>nenhum</li>']
    h.append('</ul>')
    h.append('<p>Terminou alguma? Avise no Claude que ela sai da lista. Vaga que fechou também: marque como encerrada. '
             'Formulários já preenchidos pelos agentes ficam no painel (python3 scripts/batalhao.py painel, localhost:9323). '
             'Score é aderência ao perfil, não chance de contratação.</p>')

    dest = RAIZ / 'rodadas' / hoje.isoformat()
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'lembrete-8h.html').write_text('\n'.join(h) + '\n', encoding='utf-8')
    print(f'Lembrete diário de vagas ({hoje:%d/%m}): {len(pend)} vagas para terminar, {len(conv)} convites')
    print(dest / 'lembrete-8h.html')


if __name__ == '__main__':
    main()
