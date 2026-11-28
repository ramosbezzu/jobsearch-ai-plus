#!/usr/bin/env python3
"""Funil das candidaturas a partir do tracker: o que foi enviado, o que voltou e onde trava.

Uso (rodar da raiz do repo):
  python3 scripts/funil.py              # resumo
  python3 scripts/funil.py --pendentes  # lista o que depende do candidato, do mais valioso ao menos
  python3 scripts/funil.py --followup   # enviadas ha 10 a 30 dias sem nenhum retorno (alvo de follow-up)

Retorno = qualquer sinal humano ou do ATS depois do envio (convite, teste, entrevista, rejeicao).
Convite perdido = a empresa chamou para teste/video/entrevista e a etapa nao foi feita.
Tipo = os tipos de vaga de config/plus.json (kinds), todos listados: o do setor citado nas notas, senao pelo titulo.
Aceita o tracker com o cabecalho do upstream ou o curto dos scripts antigos (a URL vem da coluna url, ou de source).
"""
import collections
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

ENVIADAS = {'applied', 'rejected', 'closed', 'withdrawn', 'no_response', 'hired'}
PENDENTES = set(pc.PENDENTES)
CONVITE = re.compile(r'convid|convite|teste |testes |v[ií]deo|entrevista|interview|assessment|falta um passo|mindsight|spark hire|dig[aá][ií]', re.I)
PERDIDO = re.compile(r'desistente|n[aã]o far[aá]|decidiu n[aã]o seguir|vencido|pendente d[oe] (candidato|voc[eê])|a[cç][aã]o d[oe] (candidato|voc[eê])|'
                     r'falta entrevista|pede teste', re.I)
SALARIO = re.compile(r'faixa salarial|pretens[aã]o informada', re.I)
ATS = ['gupy', 'inhire', 'linkedin', 'greenhouse', 'lever', 'ashby', 'workable', 'smartrecruiters',
       'solides', 'recruitee', 'teamtailor', 'quickin', 'workday', 'indeed', 'recrut.ai', 'totvs']


def canal(url):
    host = urlparse(url or '').netloc.lower()
    for nome in ATS:
        if nome in host:
            return nome
    return 'site/outros' if host else 'sem url'


def tipo(role, notes=''):
    """Tipo da vaga (kinds de config/plus.json): o do setor citado nas notas ([batalhao:<setor>]), senão pelo título."""
    sid = pc.sector_of_notes(notes)
    if sid:
        return pc.canon_kind(pc.sectors()[sid].get('kind'))
    return pc.kind_of(role)


def nivel(role):
    if re.search(r'\b(sr|s[eê]nior|senior|lead|staff|especialista)\b', role, re.I):
        return 'senior'
    if re.search(r'pleno|\bmid|\bpl\b|\bII\b', role, re.I):
        return 'pleno'
    if re.search(r'j[uú]nior|junior|\bjr\b|est[aá]gio|trainee', role, re.I):
        return 'junior'
    return 'sem nivel'


def score(notes):
    m = re.search(r'score (?:final )?(\d+)', notes)
    return int(m.group(1)) if m else None


def dias_desde(data, hoje):
    d = pc.parse_date(data)
    return (hoje - d).days if d else None


def main():
    if not pc.tracker_path().exists():
        print('job_search_tracker.csv ainda não existe: nada para analisar. Registre candidaturas (/apply ou batalhao.py record) primeiro.')
        return
    rows = [r for r in pc.read_tracker() if '[batalhao:rapidas]' not in r['notes']]
    hoje = pc.today_date()
    enviadas = [r for r in rows if r['status'] in ENVIADAS or r['status'].startswith(('interview', 'offer'))]

    # retorno = houve sinal depois do envio (status mudou ou a nota registra email/convite)
    def retorno(r):
        if r['status'] not in ('applied', 'no_response'):
            return True
        return bool(CONVITE.search(r['notes']))

    def convite(r):
        return r['status'].startswith(('interview', 'offer')) or bool(CONVITE.search(r['notes']))

    if '--pendentes' in sys.argv:
        pend = sorted((r for r in rows if r['status'] in PENDENTES), key=lambda r: -(score(r['notes']) or 0))
        print('score | status | empresa | vaga | link')
        for r in pend:
            print(f"{score(r['notes']) or '-':>5} | {r['status']} | {r['company'][:28]} | {r['role'][:48]} | {r['url']}")
        print(f'\n{len(pend)} candidaturas prontas ou quase prontas paradas esperando acao humana')
        return
    if '--followup' in sys.argv:
        alvo = []
        for r in rows:
            dias = dias_desde(r['date'], hoje)
            if r['status'] == 'applied' and not CONVITE.search(r['notes']) and dias is not None and 10 <= dias <= 30:
                alvo.append((dias, r))
        alvo.sort(key=lambda t: -(score(t[1]['notes']) or 0))
        print('dias | score | empresa | vaga | link')
        for dias, r in alvo:
            print(f"{dias:>4} | {score(r['notes']) or '-':>5} | {r['company'][:28]} | {r['role'][:48]} | {r['url']}")
        print(f'\n{len(alvo)} enviadas ha 10 a 30 dias sem retorno')
        return

    n = len(enviadas)
    com_retorno = [r for r in enviadas if retorno(r)]
    convites = [r for r in enviadas if convite(r)]
    perdidos = [r for r in convites if PERDIDO.search(r['notes'])]
    salario = [r for r in rows if SALARIO.search(r['notes']) and r['status'] == 'rejected']
    pend = [r for r in rows if r['status'] in PENDENTES]
    print(f'Tracker: {len(rows)} linhas | enviadas {n} | paradas esperando humano {len(pend)}')
    print(f'Retorno de qualquer tipo: {len(com_retorno)} ({100 * len(com_retorno) / max(n, 1):.0f}%)')
    print(f'Convites (teste, video, entrevista): {len(convites)} ({100 * len(convites) / max(n, 1):.0f}%) | perdidos ou nao feitos: {len(perdidos)}')
    print(f'Rejeicoes por faixa salarial: {len(salario)}')
    maduras = [r for r in enviadas if (dias_desde(r['date'], hoje) or 0) > 14]
    print(f'Enviadas ha mais de 14 dias: {len(maduras)} | com retorno: {sum(retorno(r) for r in maduras)}')

    def tabela(titulo, chave, fixas=()):
        """Uma linha por grupo; `fixas` aparecem sempre, na ordem dada, mesmo com zero envios."""
        grupos = collections.defaultdict(list)
        for k in fixas:
            grupos[k] = []
        for r in enviadas:
            grupos[chave(r)].append(r)
        ordem = list(fixas) + sorted((k for k in grupos if k not in fixas), key=lambda k: -len(grupos[k]))
        print(f'\n{titulo:<16} enviadas  retorno  convites')
        for k in ordem:
            g = grupos[k]
            print(f'  {str(k):<14} {len(g):>8} {sum(retorno(r) for r in g):>8} {sum(convite(r) for r in g):>9}')

    tabela('Canal', lambda r: canal(r['url']))
    tabela('Tipo', lambda r: tipo(r['role'], r['notes']), fixas=pc.kind_ids())
    tabela('Nivel no titulo', lambda r: nivel(r['role']))
    tabela('Score', lambda r: (lambda s: 'sem score' if s is None else f'{s // 10 * 10}+')(score(r['notes'])))
    tabela('Carta', lambda r: 'com carta' if r['cover_letter_file'] else 'sem carta')
    if perdidos:
        print('\nConvites perdidos ou nao feitos:')
        for r in perdidos:
            print(f"  {r['date']} {r['company']} | {r['role'][:55]}")


if __name__ == '__main__':
    main()
