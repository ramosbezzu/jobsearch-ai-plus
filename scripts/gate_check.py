#!/usr/bin/env python3
"""Checagem deterministica dos gates de elegibilidade no texto de um anuncio.

Uso (rodar da raiz do repo):
  python3 scripts/gate_check.py <arquivo.txt> [--title "<titulo>"] [--json]
  cat anuncio.txt | python3 scripts/gate_check.py - --title "..."

Le o texto do anuncio (e o titulo) e devolve, por gate, PASS / FLAG / FAIL com o trecho que
disparou. E um piso, nao um teto: o avaliador (LLM) pode rebaixar um PASS depois de ler o
anuncio, mas so pode subir um FAIL/FLAG citando o trecho do anuncio que o desmente
(ex.: "ou experiencia equivalente", "diferencial"). Gates (04-job-evaluation.md, secao 0):
  education   graduacao completa obrigatoria (gates.completed_degree_required_is_fail)
  seniority   titulo acima do nivel (gates.senior_title_regex, so quando gates.senior_titles_are_fail), ou anos
              minimos acima do limite do tipo da vaga (kinds.<tipo>.max_years)
  cnh         CNH, carteira de motorista, veiculo proprio, visitas dirigindo (gates.driving_requirement_is_fail)
  level       titulo que voce nunca quer (gates.excluded_title_regex, no titulo e no comeco do anuncio);
              regex vazia = sempre PASS
  location    presencial/hibrido fora das regioes configuradas; internacional nao remoto
  language    idioma exigido que o candidato nao declarou (gates.undeclared_languages_regex)
O codigo de saida e 1 se algum gate deu FAIL, 0 caso contrario.

Tudo o que e pessoal vem de config/plus.json (secoes kinds, gates e geography):
  kinds.<tipo>.max_years             exigencia "N+ anos" igual ao limite = FLAG; acima = FAIL. O tipo e o de
                                     plus_config.kind_of(titulo) (primeira title_regex que casa; vazia = padrao).
                                     Ajuste para a sua linha do tempo honesta (anos completos de experiencia).
                                     Configs antigas: gates.max_years_dev e gates.max_years_support ainda valem.
  gates.senior_title_regex           titulos acima do nivel buscado (com gates.senior_titles_are_fail).
  gates.excluded_title_regex         titulos fora do seu posicionamento (gate level).
  gates.undeclared_languages_regex   idiomas que voce NAO domina; tire da lista os que voce domina.
  geography.onsite_regions_regex     onde presencial/hibrido e aceito (texto sem acento, minusculo).
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402


def fold(text, keep_lines=False):
    text = re.sub('[\u2010-\u2015\u2212]', '-', text or '')
    text = re.sub(r'(url|slug):\s*\S+|https?://\S+', ' ', text)
    text = re.sub(r'seniority:\s*mid-senior level', ' ', text, flags=re.I)
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()
    # Cada sequência de espaços vira um caractere só: '\n' se continha quebra de linha, senão ' '. Assim o texto
    # com quebras (usado para achar o fim da frase) e o texto sem quebras (usado nas regex) têm os mesmos offsets.
    text = re.sub(r'\s+', lambda m: '\n' if '\n' in m.group() else ' ', text)
    return text if keep_lines else text.replace('\n', ' ')


def snippet(text, m, pad=60):
    a, b = max(0, m.start() - pad), min(len(text), m.end() + pad)
    return text[a:b].strip()


def first(pattern, text):
    return re.search(pattern, text, re.I)


# Ressalvas locais só valem dentro da mesma frase (ou item de lista) do requisito: "Diferencial: Docker" na linha de
# baixo não suaviza "Superior completo", e "graduação em andamento" não suaviza "espanhol fluente obrigatório".
SOFT_LOCAL = (r'diferencia(l|is)|desejave(l|is)|\bplus\b|nice to have|preferred|preferencialmente|\bbonus\b|'
              r'cursando|em andamento|in progress')
# Alternativas explícitas valem num raio maior, porque costumam vir na frase seguinte ("Aceitamos experiência equivalente").
SOFT_GLOBAL = (r'experiencia equivalente|experiencia pratica equivalente|equivalent (practical |work )?experience|or equivalent|'
               r'nao e obrigatori|not required|not mandatory')
BOUNDARY = re.compile(r'\n|[.!?;](?=\s)|\s[-*\u2022]\s')


def sentence_bounds(text, m):
    start = 0
    for b in BOUNDARY.finditer(text, 0, m.start()):
        start = b.end()
    nxt = BOUNDARY.search(text, m.end())
    return start, (nxt.start() if nxt else len(text))


def soft_context(text, m):
    """Ressalva perto do trecho que disparou o gate. `text` deve ser o fold com quebras de linha (mesmos offsets)."""
    start, end = sentence_bounds(text, m)
    local = text[start:end]
    if re.search(SOFT_LOCAL, local, re.I):
        return True
    return re.search(SOFT_GLOBAL, text[max(0, m.start() - 160): m.end() + 160], re.I)


# Remoto restrito a um país ou região. A trava do país do candidato (geography.remote_must_reach) não reprova.
REMOTE_LOCKS = {
    'us': r'us only|usa only|u\.s\. only|must (live|reside) in (the )?(us|usa|united states)|work authorization in the us|'
          r'us citizens?|authorized to work in the (us|united states)',
    'canada': r'canada only|must (live|reside) in canada',
    'uk': r'uk only|must (live|reside) in (the )?(uk|united kingdom)|work authorization in the uk|right to work in the uk',
    'eu': r'eu only|europe only|must (live|reside) in (the )?(europe|eu)|eu work (permit|authorization)',
    'br': r'brazil only|brasil only|somente (no )?brasil|apenas (no )?brasil|must (live|reside) in brazil',
}
LOCK_GROUP = {'us': 'us', 'usa': 'us', 'united states': 'us', 'estados unidos': 'us', 'canada': 'canada',
              'uk': 'uk', 'united kingdom': 'uk', 'reino unido': 'uk', 'brazil': 'br', 'brasil': 'br', 'br': 'br'}
EU_COUNTRIES = ('eu', 'europe', 'europa', 'portugal', 'spain', 'espanha', 'germany', 'alemanha', 'france', 'franca', 'ireland',
                'irlanda', 'netherlands', 'holanda', 'italy', 'italia', 'belgium', 'poland', 'austria', 'sweden', 'denmark')


def remote_lock(t):
    must = fold(pc.section('geography').get('remote_must_reach') or 'brazil').strip()
    own = 'eu' if must in EU_COUNTRIES else LOCK_GROUP.get(must)
    pattern = '|'.join(f'({rx})' for group, rx in REMOTE_LOCKS.items() if group != own)
    return first(pattern, t) if pattern else None


def check(text, title=''):
    gates = pc.section('gates')
    tl = fold(text, keep_lines=True)  # mesmo texto, com as quebras de linha, para achar o fim da frase
    t, tt = tl.replace('\n', ' '), fold(title)
    out = {}

    # education
    m = first(r'(ensino superior completo|superior completo|graduacao completa|formacao superior completa|'
              r'bacharelado completo|graduado em|graduada em|formado em|formada em|'
              r"bachelor'?s degree (is )?(required|mandatory)|degree required|must have a (bachelor|degree)|"
              r'requires? a (bachelor|degree)|bs/ms in|b\.?s\.? in computer)', t)
    hard_education = 'FAIL' if gates.get('completed_degree_required_is_fail', True) else 'FLAG'
    if m:
        out['education'] = ('FLAG' if soft_context(tl, m) else hard_education, snippet(t, m))
    else:
        m = first(r'(bachelor|degree|graduacao|ensino superior|faculdade)', t)
        out['education'] = ('FLAG', snippet(t, m)) if m and not soft_context(tl, m) else ('PASS', '')

    # seniority (title first, then years)
    if pc.is_senior_title(title):
        out['seniority'] = ('FAIL', f'titulo: {title}')
    else:
        cap = pc.max_years(pc.kind_of(title))
        worst = None
        req = (r'(\d{1,2})\s*\+?\s*(?:(?:a|to|-)\s*\d{1,2}\s*)?\+?\s*(?:anos|years|yrs)\s*\+?\s*(?:of\s+|de\s+)?'
               r'(?:experi|professional|profissional|hands-on|working|atuando|with\s|in\s|using|developing|building|como\s)'
               r'|(?:experi\w*|minimo|minimum|at least|pelo menos)[^.;]{0,40}?(\d{1,2})\s*\+?\s*(?:anos|years)')
        for ym in re.finditer(req, t):
            n = int(ym.group(1) or ym.group(2))
            before = t[max(0, ym.start() - 50): ym.start()]
            if n > 15 or re.search(r'(temos|somos|ha mais de|a mais de|for over|over the past|we have been|no mercado|'
                                   r'de historia|anos de mercado|filhos|we\'ve been|we have been|has spent|spent the last|founded|fundada|'
                                   r'since|company has|empresa tem|empresa com|nossa historia)', before + t[ym.start(): ym.end() + 20]):
                continue
            if n >= 2 and (worst is None or n > worst[0]):
                worst = (n, ym)
        if worst and worst[0] > cap and not soft_context(tl, worst[1]):
            out['seniority'] = ('FAIL', snippet(t, worst[1]))
        elif worst and worst[0] == cap:
            out['seniority'] = ('FLAG', snippet(t, worst[1]))
        elif gates.get('senior_titles_are_fail', True) and first(r'\b(senior|senioridade senior|nivel senior)\b(?! (leadership|management|leaders|executives|engineers|developers|team|colleagues|stakeholders|lideranca))', t):
            m = first(r'\b(senior|senioridade senior|nivel senior)\b', t)
            out['seniority'] = ('FLAG', snippet(t, m))
        else:
            out['seniority'] = ('PASS', '')

    # cnh / driving
    m = first(r'(\bcnh\b|carteira (nacional )?de (habilitacao|motorista)|habilitacao (categoria|cat\.?) ?[ab]|'
              r"veiculo proprio|carro proprio|moto propria|driver'?s licen[cs]e|valid driving licen[cs]e|own (car|vehicle)|"
              r'disponibilidade para (dirigir|viagens? de carro)|visitas? (a|aos) clientes?|atendimento externo|tecnico de campo)', t)
    hard_driving = 'FAIL' if gates.get('driving_requirement_is_fail', True) else 'FLAG'
    out['cnh'] = (('FLAG' if soft_context(tl, m) else hard_driving), snippet(t, m)) if m else ('PASS', '')

    # level (titulos que o candidato nunca quer: gates.excluded_title_regex; vazia = sempre PASS)
    excluded = pc.excluded_title_rx()
    m = excluded.search(tt + ' ' + t[:400]) if excluded else None
    out['level'] = ('FAIL', snippet(tt + ' ' + t[:400], m)) if m else ('PASS', '')

    # location
    regions = pc.region_rx(include_remote=True)
    onsite = first(r'(presencial|on-?site|hibrido|hybrid|work from office|in-office|trabalho no escritorio)', t + ' ' + tt)
    remote = first(r'(100% remoto|totalmente remoto|remoto|remote|home office|anywhere|work from home)', t + ' ' + tt)
    if onsite and not remote:
        out['location'] = ('PASS' if regions.search(t + ' ' + tt) else 'FAIL', snippet(t + ' ' + tt, onsite))
    elif onsite and remote:
        out['location'] = ('FLAG', 'texto mistura remoto e presencial/hibrido: confirmar modo real')
    elif remote:
        intl_lock = remote_lock(t)
        out['location'] = ('FAIL', snippet(t, intl_lock)) if intl_lock else ('PASS', '')
    else:
        out['location'] = ('FLAG', 'modo de trabalho nao informado')

    # language (idiomas que o candidato nao declarou)
    langs = (gates.get('undeclared_languages_regex') or '').strip()
    m = None
    if langs:
        m = first(r'((' + langs + r')'
                  r'[^.;]{0,25}(fluente|fluencia|avancado|nativo|required|fluent|fluency|native|c1|c2|b2)|'
                  r'(fluente|fluencia|avancado|fluent|fluency|native|required)[^.;]{0,20}'
                  r'(' + langs + r'))', t)
    out['language'] = (('FLAG' if soft_context(tl, m) else 'FAIL'), snippet(t, m)) if m else ('PASS', '')

    return {k: {'verdict': v[0], 'evidence': v[1]} for k, v in out.items()}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    path, title, as_json = argv[0], '', '--json' in argv
    if '--title' in argv:
        title = argv[argv.index('--title') + 1]
    if path == '-':
        text = sys.stdin.read()
    else:
        with open(path, encoding='utf-8', errors='ignore') as handle:
            text = handle.read()
    res = check(text, title)
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for k, v in res.items():
            print(f"{k:10} {v['verdict']:5} {v['evidence'][:160]}")
    return 1 if any(v['verdict'] == 'FAIL' for v in res.values()) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
