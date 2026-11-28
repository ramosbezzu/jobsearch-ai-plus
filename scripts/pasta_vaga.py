#!/usr/bin/env python3
"""Pasta única por vaga: tudo o que o candidato precisa para enviar ou acompanhar uma vaga fica junto em
output/candidaturas/<data>/<empresa>_<cargo>/:
  LEIAME.md       link, rank, status, idioma no anúncio, o que falta, notas
  CV_*.pdf        cópia do CV campeão anexado (o original em cv/champions/ não é tocado)
  Carta_*.pdf     carta compilada (o .tex continua em cover_letters/, onde compila)
  anuncio.*       anúncio completo
  respostas.md    rascunhos de respostas do formulário, se houver

Uso (rodar da raiz do repo):
  pasta_vaga.py criar --data AAAA-MM-DD --empresa E --cargo C --url U [--status S] [--rank N]
                      [--cv PDF] [--carta PDF] [--anuncio ARQ] [--respostas ARQ]
                      [--idioma TEXTO] [--falta TEXTO] [--notas TEXTO]
      --idioma      trecho literal do anúncio sobre idioma (ex.: "inglês avançado"); --ingles ainda é aceito
  pasta_vaga.py tracker <url>      monta a pasta a partir da linha do tracker com essa URL
  pasta_vaga.py tracker --pendentes [--desde AAAA-MM-DD]
                                   todas as pendentes (blocked_portal, awaiting_user, drafted)
Rodar de novo atualiza a pasta (sobrescreve LEIAME e cópias, nunca apaga nada).
O tracker pode ter o cabeçalho do upstream ou o curto dos scripts antigos (a URL vem da coluna url, ou de source).
"""
import argparse
import glob
import os
import re
import shutil
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plus_config as pc  # noqa: E402

RAIZ = str(pc.WS)
BASE = os.path.join(RAIZ, 'output', 'candidaturas')
TRACKER = str(pc.tracker_path())
PENDENTES = tuple(pc.PENDENTES)
STATUS_PT = {
    'applied': 'enviada', 'blocked_portal': 'travada no portal (falta você)',
    'awaiting_user': 'esperando resposta sua', 'drafted': 'pacote pronto, não enviada',
    'interview': 'em processo', 'rejected': 'recusada', 'closed': 'vaga encerrada',
    'discarded': 'descartada', 'no_response': 'sem resposta', 'withdrawn': 'desistência',
}


def slug(txt, n=40):
    t = unicodedata.normalize('NFKD', txt).encode('ascii', 'ignore').decode().lower()
    t = re.sub(r'[^a-z0-9]+', '-', t).strip('-')
    return t[:n].rstrip('-') or 'sem-nome'


def abs_(p):
    if not p:
        return ''
    return p if os.path.isabs(p) else os.path.join(RAIZ, p)


def copiar(src, dst_dir, nome):
    src = abs_(src)
    if not src or not os.path.isfile(src):
        return None
    dst = os.path.join(dst_dir, nome)
    shutil.copy2(src, dst)
    return nome


def achar_carta(carta):
    """O agente às vezes grava o PDF com outro nome; tenta o .pdf do mesmo .tex e variações."""
    p = abs_(carta)
    if p and os.path.isfile(p):
        return p
    if p:
        base = os.path.splitext(os.path.basename(p))[0]
        cands = [os.path.join(RAIZ, 'cover_letters', base + '.pdf')]
        curto = base.replace('cover_', '').split('_')[0]
        cands.append(os.path.join(RAIZ, 'cover_letters', curto + '.pdf'))
        for c in cands:
            if os.path.isfile(c):
                return c
    return ''


def achar_anuncio(empresa, cargo):
    pastas = glob.glob(os.path.join(RAIZ, 'documents', 'applications', '*'))
    e = slug(empresa, 20)
    melhores = [d for d in pastas if slug(os.path.basename(d)).startswith(e)]
    c = set(slug(cargo).split('-'))
    melhores.sort(key=lambda d: -len(c & set(slug(os.path.basename(d)).split('-'))))
    for d in melhores:
        f = os.path.join(d, 'job_posting.md')
        if os.path.isfile(f):
            return f
    return ''


def criar(a):
    pasta = os.path.join(BASE, a.data, f'{slug(a.empresa, 30)}_{slug(a.cargo)}')
    os.makedirs(pasta, exist_ok=True)
    arquivos = []
    if a.cv:
        arquivos.append(copiar(a.cv, pasta, os.path.basename(a.cv)))
    carta = achar_carta(a.carta)
    if carta:
        arquivos.append(copiar(carta, pasta, f'Carta_{slug(a.empresa, 30)}.pdf'))
    anuncio = a.anuncio or achar_anuncio(a.empresa, a.cargo)
    if anuncio:
        arquivos.append(copiar(anuncio, pasta, 'anuncio' + (os.path.splitext(anuncio)[1] or '.txt')))
    if a.respostas:
        arquivos.append(copiar(a.respostas, pasta, 'respostas.md'))
    arquivos = [x for x in arquivos if x]

    st = a.status or ''
    linhas = [f'# {a.empresa}: {a.cargo}', '']
    linhas.append(f'- **Candidatar:** {a.url}')
    if a.rank:
        linhas.append(f'- **Rank:** {a.rank}')
    if st:
        linhas.append(f'- **Status:** {STATUS_PT.get(st, st)} (`{st}`)')
    if a.idioma:
        linhas.append(f'- **Idioma no anúncio:** {a.idioma}')
    if a.falta:
        linhas.append(f'- **Falta:** {a.falta}')
    linhas += ['', '## Nesta pasta', '']
    for x in arquivos:
        linhas.append(f'- `{x}`')
    if not any(x.startswith('Carta_') for x in arquivos):
        linhas.append('- (sem carta compilada)')
    if a.notas:
        linhas += ['', '## Notas', '', a.notas]
    with open(os.path.join(pasta, 'LEIAME.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(linhas) + '\n')
    print(os.path.relpath(pasta, RAIZ))
    return pasta


def de_linha(x):
    notas = x.get('notes', '')
    m = re.search(r'[Ss]core (\d{2,3})', notas)
    # notas novas usam "Idioma no anúncio:"; as antigas, "Inglês no anúncio:"
    ing = re.search(r"(?:Idioma|Inglês) no anúncio: ('[^']+'|\"[^\"]+\"|[^.;]+)", notas)
    ns = argparse.Namespace(
        data=x['date'], empresa=x['company'], cargo=x['role'], url=x['url'], status=x['status'],
        rank=m.group(1) if m else '', cv=x.get('cv_file', ''), carta=x.get('cover_letter_file', ''),
        anuncio='', respostas='', idioma=ing.group(1).strip() if ing else '', falta='', notas=notas)
    return criar(ns)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('criar')
    for k in ('data', 'empresa', 'cargo', 'url'):
        c.add_argument('--' + k, required=True)
    for k in ('status', 'rank', 'cv', 'carta', 'anuncio', 'respostas', 'idioma', 'falta', 'notas'):
        c.add_argument('--' + k, default='')
    c.add_argument('--ingles', dest='idioma', default='', help=argparse.SUPPRESS)  # nome antigo de --idioma, aceito por compatibilidade
    t = sub.add_parser('tracker')
    t.add_argument('url', nargs='?')
    t.add_argument('--pendentes', action='store_true')
    t.add_argument('--desde', default='0000')
    a = ap.parse_args()
    if a.cmd == 'criar':
        criar(a)
        return
    if not os.path.exists(TRACKER):
        sys.exit('job_search_tracker.csv não existe: nada para montar.')
    rows = pc.read_tracker()
    if a.pendentes:
        alvo = [x for x in rows if x['status'] in PENDENTES and x['date'] >= a.desde]
    else:
        alvo = [x for x in rows if a.url and x['url'] == a.url]
    if not alvo:
        sys.exit('nenhuma linha do tracker encontrada')
    for x in alvo:
        de_linha(x)


if __name__ == '__main__':
    main()
