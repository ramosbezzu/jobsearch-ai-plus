#!/usr/bin/env python3
"""Configuração e utilidades compartilhadas pelos scripts da camada "plus".

Tudo o que é pessoal vive em config/plus.json (cópia local, fora do git; modelo em
config/plus.example.json). Este módulo junta esse arquivo sobre os padrões embutidos aqui
(que espelham os valores genéricos do modelo, com os dados do candidato vazios) e oferece os
auxiliares que todos os scripts reutilizam: raiz do workspace, data no fuso configurado,
regexes compiladas, tipos de vaga (kinds), idiomas (languages), setores, marcadores do Gmail
e a leitura/escrita do tracker nos dois estilos de cabeçalho. Nenhum script guarda preferência
de candidato no código: cargos, níveis, regiões, idiomas e rótulos vêm daqui.

Uso na linha de comando (rodar da raiz do repo):
  python3 scripts/plus_config.py show              # configuração efetiva (padrões + config/plus.json)
  python3 scripts/plus_config.py get <chave.pontilhada>   # ex.: candidate.notify_email
  python3 scripts/plus_config.py sectors           # setores: id, tipo, idioma, agente, PDF do CV
  python3 scripts/plus_config.py kinds             # tipos de vaga: id, rótulo, limite de anos, regex do título
  python3 scripts/plus_config.py classify "<título>" [url]   # tipo, idioma e setor que os scripts dão à vaga
  python3 scripts/plus_config.py check             # avisa o que falta preencher (e dados de exemplo esquecidos)
  python3 scripts/plus_config.py email             # imprime candidate.notify_email; erro se vazio ou de exemplo
  python3 scripts/plus_config.py agents [--write]  # gera .claude/agents/<agente>.md de cada setor a partir de
                                                   # docs/templates/batalhao-agent.md.tmpl (sem --write só mostra
                                                   # o que mudaria; nunca apaga: lista os batalhao-*.md sem setor)
Opção para qualquer comando: --config <arquivo.json> lê esse arquivo no lugar de config/plus.json
  (ex.: python3 scripts/plus_config.py --config config/plus.example.json agents).

Tipos e idiomas (kinds, languages): a vaga recebe o PRIMEIRO tipo cuja title_regex casa com o título
(sem acento e em minúsculas, como as outras regexes); o tipo com title_regex vazia é o padrão. O idioma
segue a mesma regra, com url_hosts (trechos do endereço) além da regex. O setor é o de mesmo (tipo, idioma).

Variáveis de ambiente (opcionais):
  PLUS_WORKSPACE  raiz do workspace (padrão: a pasta acima de scripts/); usada pelos testes
  PLUS_TODAY      força a data de "hoje" (AAAA-MM-DD), para testes e simulações
"""
import copy
import csv
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent


def workspace():
    """Raiz do workspace: PLUS_WORKSPACE, se definida, senão a pasta acima de scripts/."""
    env = os.environ.get('PLUS_WORKSPACE')
    return Path(env).resolve() if env else HERE.parent


WS = workspace()
CONFIG_FILE = 'config/plus.json'
_CONFIG_OVERRIDE = []  # --config <arquivo>: lê esse arquivo no lugar de config/plus.json

# Padrões embutidos: espelham os valores genéricos de config/plus.example.json, sem a persona de exemplo.
DEFAULTS = {
    'candidate': {'name': '', 'first_name': '', 'notify_email': '', 'phone': '',
                  'timezone': 'America/Sao_Paulo', 'utc_offset_hours': -3, 'response_language': 'pt-BR'},
    'kinds': {
        'suporte': {'label': 'Suporte, sistemas e implantacao',
                    'title_regex': (r'suporte|support|implanta|implementa|onboarding|sustenta|aplicac|\berp\b|\bcx\b|customer|'
                                    r'solutions engineer|professional services|service desk|helpdesk|consultor'),
                    'max_years': 4},
        'dev': {'label': 'Desenvolvimento', 'title_regex': '', 'max_years': 3},
    },
    'languages': {
        'pt': {'title_regex': (r'desenvolvedor|desenvolvedora|pessoa |analista|suporte|engenheir|implanta|j[uú]nior|pleno|'
                               r'sustenta|consultor|programador|\bde\b|\bem\b|[ãõçáéíóú]'),
               'url_hosts': ['gupy.io', 'inhire.app', '.com.br', 'solides', 'quickin', 'programathor', 'kenoby', 'vagas.com']},
        'en': {'title_regex': '', 'url_hosts': []},
    },
    'sectors': {
        'dev-ptbr': {'label': 'Desenvolvimento, empresas no Brasil', 'kind': 'dev', 'language': 'pt',
                     'agent': 'batalhao-dev-ptbr', 'cv_pdf': 'cv/champions/CV_Dev_PT.pdf',
                     'cv_source': 'cv/champions/CV_Dev_PT.tex',
                     'focus': 'Desenvolvedor(a) nos niveis e stacks do seu perfil. Remoto no pais ou presencial/hibrido na sua regiao.',
                     'boards': 'Gupy, InHire, Solides, sites proprios das empresas, LinkedIn'},
        'dev-en': {'label': 'Development in English, remote roles that reach your country', 'kind': 'dev',
                   'language': 'en', 'agent': 'batalhao-dev-en', 'cv_pdf': 'cv/champions/CV_Dev_EN.pdf',
                   'cv_source': 'cv/champions/CV_Dev_EN.tex',
                   'focus': 'Software engineer roles at the levels and stacks in your profile, remote and open to your country.',
                   'boards': 'Greenhouse, Lever, Ashby, Workable, Freehire'},
        'suporte-ptbr': {'label': 'Suporte e implantacao, empresas no Brasil', 'kind': 'suporte',
                         'language': 'pt', 'agent': 'batalhao-suporte-ptbr', 'cv_pdf': 'cv/champions/CV_Suporte_PT.pdf',
                         'cv_source': 'cv/champions/CV_Suporte_PT.tex',
                         'focus': 'Suporte a sistemas e aplicacoes e implantacao, nos niveis do seu perfil.',
                         'boards': 'Gupy, InHire, Solides, sites proprios das empresas, LinkedIn'},
        'support-en': {'label': 'Technical support and implementation in English', 'kind': 'suporte',
                       'language': 'en', 'agent': 'batalhao-support-en', 'cv_pdf': 'cv/champions/CV_Support_EN.pdf',
                       'cv_source': 'cv/champions/CV_Support_EN.tex',
                       'focus': ('Technical/application support and implementation roles at the levels in your profile, '
                                 'remote and open to your country.'),
                       'boards': 'Greenhouse, Lever, Ashby, Workable, Freehire, LinkedIn'},
    },
    'ranking': {
        'min_score': 68, 'autonomous_min_score': 72, 'internship_min_score': 65, 'max_posting_age_days': 14,
        'reminder_min_score': 80, 'reminder_urgent_min_score': 70, 'reminder_urgent_days': 5,
        'adjustments': {'level_match': 3, 'junior_bonus': 4, 'seniority_flag_penalty': -5,
                        'contract_foreign_currency': 3, 'salary_inside_target': 2, 'proximity_corridor': 8,
                        'fresh_posting_bonus': 2, 'stale_posting_days': 10, 'stale_posting_penalty': -5,
                        'many_applicants_threshold': 200, 'many_applicants_penalty': -2,
                        'aggregator_only_penalty': -3, 'missing_core_tool_penalty': -5,
                        'missing_core_tool_cap': -10, 'score_cap': 100},
    },
    'gates': {
        'completed_degree_required_is_fail': True, 'driving_requirement_is_fail': True,
        'senior_titles_are_fail': True,
        'senior_title_regex': (r'\b(senior|sr\.?|lead|staff|principal|tech lead|head|especialista senior|specialist iii|'
                               r'engineer iii|gerente|manager|coordenador)\b'),
        'excluded_title_regex': (r'\bn1\b|nivel 1|tier 1|level 1 support|l1 support|call ?center|telemarketing|televendas|'
                                 r'\bsac\b|atendente|operador de|help ?desk n1|vendas|sales representative|\bsdr\b|\bbdr\b'),
        'undeclared_languages_regex': 'espanhol|alemao|frances|italiano|japones|mandarim|spanish|german|french|hebrew|polish',
    },
    'geography': {
        'onsite_regions_regex': ('sao paulo|grande sao paulo|osasco|barueri|alphaville|santo andre|sao bernardo|sao caetano|'
                                 'guarulhos|carapicuiba|diadema|maua|mogi das cruzes|taboao da serra|cotia|embu|'
                                 'itapevi|jandira|suzano|aruja|remoto|remote|home office|anywhere'),
        'proximity_regex': '',
        'remote_must_reach': 'brazil',
    },
    'portals': {
        'blocked_domains': ['indeed.com', 'catho.com.br'],
        'pace_seconds': {'linkedin.com': 60, 'gupy.io': 25, 'gupy.com.br': 25, 'default': 12},
        'linkedin_searches_per_agent': 4,
        'ashby_boards': [],
    },
    'language_search': {
        'language': 'ingles',
        'posting_terms': ['ingles avancado', 'ingles fluente', 'fluencia em ingles', 'bilingue', 'english fluent',
                          'fluent english', 'advanced english', 'C1', 'C2'],
        'explicit_level_bonus': 5,
    },
    'gmail': {
        'label_prefix': 'Candidaturas', 'internship_label_prefix': 'Estagios',
        'labels': {
            'open': 'Em aberto', 'action_required': 'Em aberto/Exige sua acao', 'closed': 'Encerradas', 'paused': 'Pausadas',
            'talent_pool': 'Banco de talentos', 'quick_jobs': 'Vagas rapidas', 'invitation_open': 'Convite aberto',
            'invitation_lost': 'Convite perdido', 'underqualified': 'Underqualified', 'stale': 'Antigas sem retorno',
            'daily_links': 'LINKS DE VAGAS PARA SE CANDIDATAR', 'internship_links': 'LINKS DE ESTÁGIOS PARA SE CANDIDATAR',
        },
    },
    'email': {'quick_jobs_label': 'Vagas rapidas'},
    'filters': {'carreiras_include_regex': '', 'carreiras_exclude_regex': ''},
    'monitor': {'trilhas': None},
}
# Seções que o usuário substitui por inteiro (não se misturam com os padrões): setores, tipos e idiomas.
WHOLESALE = ('sectors', 'kinds', 'languages')

UPSTREAM_HEADER = ['date', 'company', 'sector', 'role', 'role_type', 'channel', 'status', 'contact_person',
                   'fit_rating', 'notes', 'cv_file', 'cover_letter_file', 'source', 'deadline']
TRACKER_HEADER = UPSTREAM_HEADER + ['url']
# Estados do tracker: os do upstream mais os que só existem na camada plus.
STATUS_UPSTREAM = ('drafted', 'applied', 'interview', 'offer', 'hired', 'rejected', 'no_response', 'offer_declined', 'withdrawn')
STATUS_PLUS = ('blocked_portal', 'awaiting_user', 'closed', 'discarded')
PENDENTES = ('blocked_portal', 'awaiting_user', 'drafted')

_CACHE = {}
_USER = {}


def die(message):
    """Encerra o script com uma mensagem clara (stderr, código 1)."""
    raise SystemExit(message)


def _merge(base, over, top=True):
    out = copy.deepcopy(base)
    for key, value in (over or {}).items():
        if top and key in WHOLESALE:
            out[key] = copy.deepcopy(value)  # setores, tipos e idiomas do usuário substituem os padrões por inteiro
        elif isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value, top=False)
        else:
            out[key] = copy.deepcopy(value)
    return out


def use_config(path):
    """Lê `path` no lugar de config/plus.json (opção --config da linha de comando)."""
    _CONFIG_OVERRIDE[:] = [Path(path).resolve()]
    _CACHE.clear()
    _USER.clear()


def config_path():
    return _CONFIG_OVERRIDE[0] if _CONFIG_OVERRIDE else workspace() / CONFIG_FILE


def _stamp(path):
    return (str(path), path.stat().st_mtime_ns, path.stat().st_size) if path.exists() else (str(path), None, None)


def user_config():
    """O conteúdo cru de config/plus.json (ou {} sem o arquivo), sem os padrões. Não modifique o resultado."""
    load()
    return next(iter(_USER.values()), {})


def load():
    """Configuração efetiva: config/plus.json (se existir) por cima dos padrões. Não modifique o resultado."""
    path = config_path()
    stamp = _stamp(path)
    if stamp in _CACHE:
        return _CACHE[stamp]
    nome = path.name if _CONFIG_OVERRIDE else 'config/plus.json'
    user = {}
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            die(f'{nome} inválido ({exc}). Corrija o JSON ou copie de novo config/plus.example.json.')
        if not isinstance(user, dict):
            die(f'{nome} precisa ser um objeto JSON (chaves e valores).')
    elif _CONFIG_OVERRIDE:
        die(f'--config: arquivo não encontrado ({path}).')
    cfg = _merge(DEFAULTS, user)
    cfg['sectors'] = _clean_sectors(cfg.get('sectors'))
    # sem tipos ou idiomas válidos na config, valem os do modelo (os dois do config/plus.example.json)
    cfg['kinds'] = _clean_named(cfg.get('kinds'), {'label': '', 'title_regex': '', 'max_years': None}) \
        or _clean_named(DEFAULTS['kinds'], {})
    cfg['languages'] = _clean_named(cfg.get('languages'), {'title_regex': '', 'url_hosts': []}) \
        or _clean_named(DEFAULTS['languages'], {})
    _CACHE.clear()
    _CACHE[stamp] = cfg
    _USER.clear()
    _USER[stamp] = user
    return cfg


def _clean_sectors(raw):
    out = {}
    for sid, cfg in (raw or {}).items():
        if str(sid).startswith('_') or not isinstance(cfg, dict):
            continue
        item = {'label': '', 'kind': '', 'language': '', 'agent': f'batalhao-{sid}', 'cv_pdf': '', 'cv_source': '',
                'focus': '', 'boards': ''}
        item.update(cfg)
        out[sid] = item
    return out


def _clean_named(raw, base):
    """Entradas de kinds/languages: sem as chaves de comentário (_...), ids em minúsculas, campos ausentes preenchidos."""
    out = {}
    for key, cfg in (raw or {}).items() if isinstance(raw, dict) else ():
        if str(key).startswith('_') or not isinstance(cfg, dict):
            continue
        item = copy.deepcopy(base)
        item.update({k: v for k, v in cfg.items() if not str(k).startswith('_')})
        out[str(key).strip().lower()] = item
    return out


def section(name):
    return load().get(name) or {}


def get(dotted, default=None):
    """Valor de uma chave pontilhada (ex.: 'kinds.dev.max_years')."""
    node = load()
    for part in dotted.split('.'):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


# ---------- candidato ----------

def quem():
    """Como os textos se referem ao candidato: o primeiro nome configurado, ou 'o candidato'."""
    cand = section('candidate')
    first = (cand.get('first_name') or '').strip()
    if not first:
        first = ((cand.get('name') or '').split() or [''])[0]
    return first or 'o candidato'


def require(dotted, quando):
    """Valor obrigatório de config/plus.json, só no ponto de uso; vazio vira erro claro em português."""
    value = get(dotted)
    if value in (None, '', []):
        die(f'{dotted} está vazio em config/plus.json (necessário para {quando}). '
            f'Copie config/plus.example.json para config/plus.json e preencha essa chave.')
    return value


EXAMPLE_EMAIL = re.compile(r'@example\.(com|net|org)$', re.I)


def is_example_candidate():
    """True se candidate ainda tem os dados do config/plus.example.json (nome, email ou telefone de exemplo)."""
    cand = section('candidate')
    return ((cand.get('name') or '') == 'Alex Example'
            or bool(EXAMPLE_EMAIL.search((cand.get('notify_email') or '').strip()))
            or (cand.get('phone') or '').replace(' ', '') == '+551190000-0000')


def require_email(quando='enviar o email diário'):
    """notify_email: o único destinatário permitido é o próprio candidato. Recusa o endereço de exemplo."""
    value = str(require('candidate.notify_email', quando)).strip()
    if EXAMPLE_EMAIL.search(value):
        die(f'candidate.notify_email ainda é o endereço de exemplo ({value}). Ponha o seu email em config/plus.json '
            f'(necessário para {quando}).')
    return value


def require_name(quando='montar documentos com o nome do candidato'):
    return require('candidate.name', quando)


# ---------- datas ----------

def tzinfo():
    cand = section('candidate')
    try:
        return ZoneInfo(cand.get('timezone') or 'America/Sao_Paulo')
    except Exception:  # tzdata ausente (ex.: Windows) ou nome inválido: cai no deslocamento fixo
        return dt.timezone(dt.timedelta(hours=float(cand.get('utc_offset_hours', -3))))


def now():
    return dt.datetime.now(tzinfo())


def now_naive():
    """Relógio de parede no fuso configurado, sem tzinfo (para carimbos legíveis)."""
    return now().replace(tzinfo=None)


def today_date():
    forced = os.environ.get('PLUS_TODAY')
    return dt.date.fromisoformat(forced) if forced else now().date()


def today():
    return today_date().isoformat()


def parse_date(text):
    try:
        return dt.date.fromisoformat((text or '').strip()[:10])
    except ValueError:
        return None


# ---------- texto e regexes ----------

def fold(text):
    """Minúsculas sem acentos (para casar com as regexes de config, que são sem acento)."""
    return unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()


def rx(pattern, chave, flags=re.I):
    try:
        return re.compile(pattern, flags)
    except re.error as exc:
        die(f'Regex inválida em {chave} de config/plus.json: {exc}')


def _split_alternatives(pattern):
    parts, depth, current, escaped = [], 0, [], False
    for ch in pattern:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == '\\':
            current.append(ch)
            escaped = True
        else:
            if ch in '([':
                depth += 1
            elif ch in ')]':
                depth -= 1
            if ch == '|' and depth == 0:
                parts.append(''.join(current))
                current = []
            else:
                current.append(ch)
    parts.append(''.join(current))
    return parts


REMOTE_WORDS = ('remoto', 'remote', 'home office', 'anywhere')


def region_rx(include_remote=True):
    """geography.onsite_regions_regex compilada. Casa com texto sem acento e em minúsculas (use fold()).
    Sem include_remote, tira as alternativas de trabalho remoto (para checar só o local físico)."""
    pattern = section('geography').get('onsite_regions_regex') or ''
    if not pattern:
        return re.compile(r'$^')
    if not include_remote:
        kept = [p for p in _split_alternatives(pattern) if p.strip().lower() not in REMOTE_WORDS]
        pattern = '|'.join(kept) or r'$^'
    return rx(pattern, 'geography.onsite_regions_regex')


def in_region(text, include_remote=False):
    return bool(region_rx(include_remote).search(fold(text)))


def undeclared_languages_rx():
    pattern = section('gates').get('undeclared_languages_regex') or ''
    return rx(pattern, 'gates.undeclared_languages_regex') if pattern else None


def remote_countries():
    """Nomes que contam como 'o remoto alcança o meu país' (geography.remote_must_reach)."""
    must = (section('geography').get('remote_must_reach') or '').strip().lower()
    if must in ('brazil', 'brasil', 'br', ''):
        return {'br', 'brazil', 'brasil'}
    return {must}


def matches(regex, text):
    """A regex casa com o texto sem acento e em minúsculas (como as regexes da config) ou com o texto só em
    minúsculas (para regexes que citam letras acentuadas, como [ãõç])."""
    if regex is None:
        return False
    return bool(regex.search(fold(text)) or regex.search((text or '').lower()))


def senior_excluded():
    return bool(section('gates').get('senior_titles_are_fail', True))


def senior_title_rx():
    """gates.senior_title_regex compilada (None se vazia). Só vale como corte quando gates.senior_titles_are_fail."""
    pattern = section('gates').get('senior_title_regex') or ''
    return rx(pattern, 'gates.senior_title_regex') if pattern else None


def excluded_title_rx():
    """gates.excluded_title_regex compilada (None se vazia: nenhum título é excluído por ela)."""
    pattern = section('gates').get('excluded_title_regex') or ''
    return rx(pattern, 'gates.excluded_title_regex') if pattern else None


def is_senior_title(title):
    """Título acima do nível buscado: gates.senior_titles_are_fail ligado e gates.senior_title_regex casa."""
    return senior_excluded() and matches(senior_title_rx(), title)


def is_excluded_title(title):
    """Título que o candidato nunca quer (gates.excluded_title_regex)."""
    return matches(excluded_title_rx(), title)


def eligibility_gate_keys():
    """Gates do seen_jobs.json que precisam estar PASS (ou ausentes); formação e CNH só contam se a config os trata como FAIL."""
    gates = section('gates')
    keys = []
    if gates.get('completed_degree_required_is_fail', True):
        keys.append('education_gate')
    keys += ['experience_evidence_gate', 'location_gate']
    if gates.get('driving_requirement_is_fail', True):
        keys.append('cnh_gate')
    keys.append('language_gate')
    return keys


def ineligible_reason(job, hoje=None):
    """Motivo para uma vaga do seen_jobs.json NÃO ser recomendada nem enviada (None = elegível).

    Mesmo filtro para o pool do /apply-x4 e para o email diário: gate FAIL, senioridade FAIL, título acima do nível
    (gates.senior_title_regex, quando gates.senior_titles_are_fail), título excluído (gates.excluded_title_regex)
    e anúncio mais velho que ranking.max_posting_age_days.
    """
    for key in eligibility_gate_keys():
        if job.get(key) not in (None, '', 'PASS'):
            return f'{key} {job.get(key)}'
    if job.get('seniority_gate') == 'FAIL':
        return 'seniority_gate FAIL'
    notes = job.get('notes') or ''
    title = job.get('title') or ''
    if is_senior_title(title) or (senior_excluded() and re.search(r'\b(sr|senior|s[eê]nior)\b', notes, re.I)
                                  and 'stretch' in notes.lower()):
        return 'título acima do nível'
    if is_excluded_title(title):
        return 'título excluído (gates.excluded_title_regex)'
    # /scrape grava posted_date; os registros do batalhão (avaliadas) usam posted
    posted = str(job.get('posted') or job.get('posted_date') or '')[:10]
    if not re.match(r'\d{4}-\d{2}-\d{2}$', posted):
        posted = ''  # data ausente ou fora do formato: sem filtro, nunca chute
    if posted:
        hoje = hoje or today_date()
        limite = (hoje - dt.timedelta(days=max_posting_age_days())).isoformat()
        if posted < limite:
            return f'anúncio de {posted}, mais velho que {max_posting_age_days()} dias'
    return None


def min_score():
    return int(section('ranking').get('min_score', 68))


def internship_min_score():
    return int(section('ranking').get('internship_min_score', 65))


def max_posting_age_days():
    return int(section('ranking').get('max_posting_age_days', 14))


def blocked_domains():
    return tuple(str(d).lower() for d in section('portals').get('blocked_domains') or [])


def pace_gaps():
    """(segundos por domínio, segundos padrão) de portals.pace_seconds."""
    table = dict(section('portals').get('pace_seconds') or {})
    default = int(table.pop('default', 12))
    return {str(k).lower(): int(v) for k, v in table.items()}, default


# ---------- tipos de vaga (kinds) e idiomas (languages) ----------

# Grafias equivalentes de um mesmo tipo (configs antigas usavam support e suporte para o mesmo setor). Só valem
# quando o nome escrito não é um tipo configurado e o equivalente é.
KIND_ALIASES = (('suporte', 'support'), ('dev', 'development', 'desenvolvimento'))
DEFAULT_MAX_YEARS = 3
# Config antiga (antes de kinds.<tipo>.max_years): gates.max_years_dev e gates.max_years_support.
LEGACY_YEARS_KEYS = {'dev': 'max_years_dev', 'development': 'max_years_dev', 'desenvolvimento': 'max_years_dev',
                     'suporte': 'max_years_support', 'support': 'max_years_support'}


def kinds():
    """Tipos de vaga configurados, na ordem da config: {id: {'label', 'title_regex', 'max_years'}}."""
    return load()['kinds']


def kind_ids():
    return list(kinds())


def canon_kind(kind):
    k = (kind or '').strip().lower()
    known = kinds()
    if k in known:
        return k
    for group in KIND_ALIASES:
        if k in group:
            for alias in group:
                if alias in known:
                    return alias
    return k


def fallback_kind():
    """O tipo padrão: o primeiro com title_regex vazia (senão o último configurado)."""
    known = kinds()
    for kid, cfg in known.items():
        if not (cfg.get('title_regex') or '').strip():
            return kid
    return list(known)[-1] if known else ''


def kind_of(title):
    """Tipo da vaga pelo título: o PRIMEIRO tipo cuja title_regex casa (sem acento, minúsculas); senão o tipo padrão."""
    for kid, cfg in kinds().items():
        pattern = (cfg.get('title_regex') or '').strip()
        if pattern and matches(rx(pattern, f'kinds.{kid}.title_regex'), title):
            return kid
    return fallback_kind()


def kind_label(kind):
    """Rótulo de um tipo (kinds.<tipo>.label); sem rótulo, o próprio id."""
    k = canon_kind(kind)
    return ((kinds().get(k) or {}).get('label') or '').strip() or k


def max_years(kind):
    """Limite honesto de anos de experiência para o tipo: pedir exatamente isso é FLAG, mais é FAIL.

    Ordem: kinds.<tipo>.max_years escrito em config/plus.json; senão a chave antiga gates.max_years_dev (dev) ou
    gates.max_years_support (suporte/support), se estiver em config/plus.json; senão o valor do tipo nos padrões;
    senão 3."""
    k = canon_kind(kind)
    user = user_config()
    user_kinds = user.get('kinds') if isinstance(user.get('kinds'), dict) else {}
    user_kind = {key.strip().lower(): v for key, v in user_kinds.items() if isinstance(v, dict)}.get(k) or {}
    if user_kind.get('max_years') not in (None, ''):
        return int(user_kind['max_years'])
    legacy = LEGACY_YEARS_KEYS.get(k)
    user_gates = user.get('gates') if isinstance(user.get('gates'), dict) else {}
    if legacy and user_gates.get(legacy) not in (None, ''):
        return int(user_gates[legacy])
    value = (kinds().get(k) or {}).get('max_years')
    return int(value) if value not in (None, '') else DEFAULT_MAX_YEARS


def tipo_da_trilha(nome):
    """Tipo de uma trilha do monitor (monitor_vagas.py) que não diz o tipo, pelo nome: estagio se começa com "Est";
    um tipo de kinds se o nome começa com o id dele ou é o rótulo dele; senão rapida."""
    nome_f = fold(nome).strip()
    if nome_f.startswith('est'):
        return 'estagio'
    for kid in kind_ids():
        if nome_f.startswith(fold(kid)) or nome_f == fold(kind_label(kid)):
            return kid
    return 'rapida'


def kind_terms(kind):
    """Palavras de busca de um tipo, tiradas do rótulo: 'Suporte, sistemas e implantacao' vira
    ['suporte', 'sistemas', 'implantacao'] (corta em vírgula, barra, ponto e vírgula, ' e ', ' and ', ' ou ', ' or ')."""
    out = []
    for part in re.split(r'[,/;&]|\s+(?:e|and|ou|or)\s+', kind_label(kind)):
        part = part.strip().lower()
        if len(part) >= 3 and part not in out:
            out.append(part)
    return out or [canon_kind(kind)]


def search_terms():
    """Palavras de busca de todos os tipos configurados, na ordem da config, sem repetição."""
    out = []
    for kid in kinds():
        out += [t for t in kind_terms(kid) if t not in out]
    return out


GENERIC_DEV_WORDS = (r'desenvolv|developer|programador|software engineer|engenheir\w+ de software|'
                     r'full[ -]?stack|back[ -]?end|front[ -]?end')


def title_include_pattern():
    """Regex dos títulos que interessam por padrão (carreiras.py, search-live-ashby.py): a união das title_regex
    não vazias dos tipos mais palavras genéricas de desenvolvimento de software (cargo, nunca stack)."""
    parts = [(cfg.get('title_regex') or '').strip() for cfg in kinds().values()]
    return '|'.join(f'(?:{p})' for p in [p for p in parts if p] + [GENERIC_DEV_WORDS])


def languages():
    """Idiomas configurados, na ordem da config: {id: {'title_regex', 'url_hosts'}}."""
    return load()['languages']


def fallback_language():
    """O idioma padrão: o primeiro com title_regex e url_hosts vazios (senão o último configurado)."""
    known = languages()
    for lid, cfg in known.items():
        if not (cfg.get('title_regex') or '').strip() and not [h for h in cfg.get('url_hosts') or [] if str(h).strip()]:
            return lid
    return list(known)[-1] if known else ''


def language_of(title, url=''):
    """Idioma da vaga: o PRIMEIRO idioma cuja title_regex casa com o título ou cujo url_hosts aparece no endereço
    (em minúsculas); senão o idioma padrão."""
    link = (url or '').lower()
    for lid, cfg in languages().items():
        pattern = (cfg.get('title_regex') or '').strip()
        hosts = [str(h).strip().lower() for h in cfg.get('url_hosts') or [] if str(h).strip()]
        if (pattern and matches(rx(pattern, f'languages.{lid}.title_regex'), title)) or any(h in link for h in hosts):
            return lid
    return fallback_language()


def response_language():
    """Idioma em que skills e agentes falam com o candidato (candidate.response_language)."""
    return (section('candidate').get('response_language') or DEFAULTS['candidate']['response_language']).strip()


COUNTRY_CODES = {'brazil': 'BR', 'brasil': 'BR', 'portugal': 'PT', 'united states': 'US', 'usa': 'US',
                 'estados unidos': 'US', 'canada': 'CA', 'united kingdom': 'GB', 'uk': 'GB', 'reino unido': 'GB',
                 'mexico': 'MX', 'argentina': 'AR', 'chile': 'CL', 'colombia': 'CO', 'spain': 'ES', 'espanha': 'ES',
                 'germany': 'DE', 'alemanha': 'DE', 'france': 'FR', 'franca': 'FR', 'ireland': 'IE', 'irlanda': 'IE'}


def country_code():
    """Código de duas letras do país de geography.remote_must_reach (para filtros de busca); '' se for região ou
    nome desconhecido (a busca então fica sem filtro de país)."""
    must = fold(section('geography').get('remote_must_reach') or '').strip()
    if must in COUNTRY_CODES:
        return COUNTRY_CODES[must]
    return must.upper() if re.fullmatch(r'[a-z]{2}', must) and must != 'eu' else ''


# ---------- setores ----------

def sectors():
    return load()['sectors']


def sector_ids():
    return list(sectors())


def sector_for(kind, language):
    """Id do setor configurado para (tipo, idioma), ou None quando não há setor para essa combinação."""
    for sid, cfg in sectors().items():
        if canon_kind(cfg.get('kind')) == canon_kind(kind) and (cfg.get('language') or '').lower() == (language or '').lower():
            return sid
    return None


def sector_of(title, url=''):
    """Id do setor de uma vaga: o do mesmo (kind_of(título), language_of(título, url)), ou None se não há."""
    return sector_for(kind_of(title), language_of(title, url))


def sector_of_notes(notes):
    """Setor citado nas notas do tracker ([batalhao:<setor>] ou [batalhao:x4-<setor>]), se for um setor configurado."""
    m = re.search(r'\[batalhao:(?:x4-)?([\w-]+)\]', notes or '')
    return m.group(1) if m and m.group(1) in sectors() else None


def sector_cv_pdf(sid):
    return (sectors().get(sid) or {}).get('cv_pdf', '')


def cv_padrao():
    """Nome do PDF do CV padrão (email de vagas): o cv_pdf do primeiro setor da config que tem um."""
    for sid in sectors():
        if sector_cv_pdf(sid):
            return Path(sector_cv_pdf(sid)).name
    return ''


# ---------- Gmail e email diário ----------

def gmail_label(key):
    """Nome (sem prefixo) do marcador gmail.labels.<key>; também é a etiqueta do assunto dos emails de links."""
    labels = section('gmail').get('labels') or {}
    name = str(labels.get(key) or DEFAULTS['gmail']['labels'].get(key) or '').strip()
    if not name:
        die(f'gmail.labels.{key} está vazio ou não existe em config/plus.json (veja config/plus.example.json).')
    return name


def gmail_label_full(key, internship=False):
    """Nome completo do marcador: <gmail.label_prefix>/<nome> (ou gmail.internship_label_prefix com internship)."""
    prefix = str(section('gmail').get('internship_label_prefix' if internship else 'label_prefix') or '').strip().strip('/')
    name = gmail_label(key)
    return f'{prefix}/{name}' if prefix else name


def quick_jobs_label():
    """Rótulo da categoria de vagas rápidas no email diário (email.quick_jobs_label)."""
    return str(section('email').get('quick_jobs_label') or DEFAULTS['email']['quick_jobs_label']).strip()


def language_search():
    """Seção language_search (agente linkedin-c1): language, posting_terms, explicit_level_bonus."""
    return {k: copy.deepcopy(v) for k, v in section('language_search').items() if not str(k).startswith('_')}


# ---------- ferramentas externas ----------

def private_dir():
    path = workspace() / 'output' / 'private'
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass
    return path


def find_playwright_cli():
    """playwright-cli.js: PLAYWRIGHT_CLI_JS, senão o cache do npx (o mais recente)."""
    env = os.environ.get('PLAYWRIGHT_CLI_JS')
    if env:
        if not Path(env).is_file():
            die(f'PLAYWRIGHT_CLI_JS aponta para um arquivo que não existe: {env}')
        return Path(env)
    found = list((Path.home() / '.npm/_npx').glob('*/node_modules/@playwright/cli/playwright-cli.js'))
    if not found:
        die('Playwright CLI não encontrado no cache do npx. Rode `npx @playwright/cli --help` uma vez para instalá-lo '
            '(ou aponte PLAYWRIGHT_CLI_JS para o playwright-cli.js).')
    return max(found, key=lambda p: p.stat().st_mtime)


def find_chromium():
    """Executável do Chromium do Playwright: PLAYWRIGHT_CHROMIUM_EXECUTABLE, senão o cache do Playwright; None se ausente."""
    env = os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE')
    if env:
        return Path(env) if Path(env).is_file() else None
    found = list((Path.home() / '.cache/ms-playwright').glob('chromium-*/chrome-linux64/chrome'))
    if not found:
        return None
    return max(found, key=lambda p: int(re.sub(r'\D', '', p.parents[1].name.split('-')[-1]) or 0))


# ---------- tracker (cabeçalho do upstream ou o curto dos scripts antigos) ----------

def tracker_path():
    return workspace() / 'job_search_tracker.csv'


def row_url(row):
    """URL de uma linha do tracker: coluna url; senão a coluna source quando ela é um link (jeito do /apply do upstream)."""
    url = (row.get('url') or '').strip()
    if url:
        return url
    source = (row.get('source') or '').strip()
    return source if re.match(r'https?://', source, re.I) else ''


def _header_fields(path):
    with open(path, newline='', encoding='utf-8-sig') as handle:
        first = handle.readline()
    return next(csv.reader([first.rstrip('\r\n')]), [])


def ensure_tracker(path=None):
    """Garante um tracker utilizável e devolve os nomes das colunas do arquivo.
    Ausente ou vazio: cria com o cabeçalho do upstream mais `url`. Existente sem `url`: acrescenta
    `,url` só na linha de cabeçalho (as linhas de dados não são tocadas). Chamar sob lock."""
    path = Path(path or tracker_path())
    if not path.exists() or path.stat().st_size == 0:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(','.join(TRACKER_HEADER) + '\n', encoding='utf-8')
        return list(TRACKER_HEADER)
    fields = _header_fields(path)
    if 'url' not in fields:
        with open(path, newline='', encoding='utf-8-sig') as handle:
            raw = handle.read()
        head, sep, rest = raw.partition('\n')
        eol = '\r' if head.endswith('\r') else ''
        tmp = path.with_suffix('.tmp')
        with open(tmp, 'w', newline='', encoding='utf-8') as handle:
            handle.write(head.rstrip('\r') + ',url' + eol + sep + rest)
        tmp.replace(path)
        fields.append('url')
    return fields


def read_tracker(path=None):
    """Linhas do tracker como dicts (valores ausentes viram ''); a chave `url` sempre existe (ver row_url)."""
    path = Path(path or tracker_path())
    if not path.exists():
        return []
    rows = []
    with open(path, newline='', encoding='utf-8-sig') as handle:
        for raw in csv.DictReader(handle):
            row = {k: (v or '') for k, v in raw.items() if k is not None and not isinstance(v, list)}
            row['url'] = row_url(row)
            rows.append(row)
    return rows


def append_row(values, path=None):
    """Acrescenta uma linha ao tracker com as colunas do próprio arquivo (restval '', chaves extras ignoradas).
    Chamar sob lock (batalhao.locked)."""
    path = Path(path or tracker_path())
    fields = ensure_tracker(path)
    with open(path, 'rb') as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        if size:
            handle.seek(size - 1)
            needs_newline = handle.read(1) != b'\n'
        else:
            needs_newline = False
    with open(path, 'a', newline='', encoding='utf-8') as handle:
        if needs_newline:
            handle.write('\n')
        csv.DictWriter(handle, fieldnames=fields, restval='', extrasaction='ignore', lineterminator='\n').writerow(values)


# ---------- linha de comando ----------

def _cmd_check():
    problems = 0
    cand = section('candidate')
    if not config_path().exists():
        print('AVISO: config/plus.json não existe; usando só os padrões. Copie config/plus.example.json e edite.')
        problems += 1
    for key in ('name', 'first_name', 'notify_email'):
        if not cand.get(key):
            print(f'AVISO: candidate.{key} vazio.')
            problems += 1
    if is_example_candidate():
        print('AVISO: candidate ainda tem dados de exemplo (Alex Example, @example.com ou +55 11 90000-0000). Ponha os seus: '
              'o email diário vai para candidate.notify_email e os agentes usam nome e telefone nos formulários.')
        problems += 1
    problems += _check_regexes()
    fallbacks = [k for k, c in kinds().items() if not (c.get('title_regex') or '').strip()]
    if len(fallbacks) != 1:
        print(f'AVISO: kinds precisa de exatamente um tipo com title_regex vazia (o padrão); hoje: {fallbacks or "nenhum"}.')
        problems += 1
    sem_idioma = [k for k, c in languages().items()
                  if not (c.get('title_regex') or '').strip() and not [h for h in c.get('url_hosts') or [] if str(h).strip()]]
    if len(sem_idioma) != 1:
        print(f'AVISO: languages precisa de exatamente um idioma com title_regex e url_hosts vazios (o padrão); '
              f'hoje: {sem_idioma or "nenhum"}.')
        problems += 1
    for sid, cfg in sectors().items():
        if canon_kind(cfg.get('kind')) not in kinds():
            print(f'AVISO: setor {sid}: kind "{cfg.get("kind")}" não está em kinds ({", ".join(kinds())}).')
            problems += 1
        if (cfg.get('language') or '').lower() not in languages():
            print(f'AVISO: setor {sid}: language "{cfg.get("language")}" não está em languages ({", ".join(languages())}).')
            problems += 1
        pdf = cfg.get('cv_pdf')
        if not pdf or not (workspace() / pdf).is_file():
            print(f'AVISO: setor {sid}: CV não encontrado ({pdf or "cv_pdf vazio"}).')
            problems += 1
        agent = agent_name(sid)
        if not (workspace() / '.claude' / 'agents' / f'{agent}.md').is_file():
            print(f'AVISO: setor {sid}: agente .claude/agents/{agent}.md não existe '
                  f'(gere com: python3 scripts/plus_config.py agents --write).')
            problems += 1
    if not (workspace() / 'documents/applications/RESPOSTAS-CONFIRMADAS.md').is_file():
        print('AVISO: documents/applications/RESPOSTAS-CONFIRMADAS.md não existe (modelo em docs/templates/); '
              'sem ele toda pergunta de triagem vira pendência.')
        problems += 1
    print('config OK' if not problems else f'{problems} aviso(s)')
    return 0


def _check_regexes():
    """Compila cada regex da config; devolve quantas estão inválidas (com aviso, sem encerrar)."""
    bad = 0
    pares = [(f'kinds.{k}.title_regex', c.get('title_regex')) for k, c in kinds().items()]
    pares += [(f'languages.{k}.title_regex', c.get('title_regex')) for k, c in languages().items()]
    pares += [(f'gates.{k}', section('gates').get(k)) for k in ('senior_title_regex', 'excluded_title_regex',
                                                                'undeclared_languages_regex')]
    pares += [(f'filters.{k}', section('filters').get(k)) for k in ('carreiras_include_regex', 'carreiras_exclude_regex')]
    pares += [(f'geography.{k}', section('geography').get(k)) for k in ('onsite_regions_regex', 'proximity_regex')]
    for chave, pattern in pares:
        try:
            re.compile(pattern or '')
        except re.error as exc:
            print(f'AVISO: regex inválida em {chave}: {exc}')
            bad += 1
    return bad


# ---------- gerador dos agentes de setor ----------

AGENT_TEMPLATE = 'docs/templates/batalhao-agent.md.tmpl'
AGENT_NAME_RX = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]*$')
AGENTS_FORA_DOS_SETORES = ('batalhao-freela',)  # agentes batalhao-* que não são setor e nunca contam como órfãos


def agent_name(sid):
    """Nome do agente de um setor: sectors.<setor>.agent, ou batalhao-<setor>."""
    return ((sectors().get(sid) or {}).get('agent') or '').strip() or f'batalhao-{sid}'


def agent_template_path():
    """docs/templates/batalhao-agent.md.tmpl do workspace (ou, se ausente, o que vem com o repo)."""
    for base in (workspace(), HERE.parent):
        path = base / AGENT_TEMPLATE
        if path.is_file():
            return path
    die(f'{AGENT_TEMPLATE} não encontrado. Ele vem com o repo (git pull).')


def _yaml_text(value):
    """Valor seguro dentro de uma string YAML entre aspas duplas (uma linha só)."""
    return ' '.join(str(value).split()).replace('\\', '\\\\').replace('"', '\\"')


def render_agent(sid, template=None):
    """Texto do .claude/agents/<agente>.md de um setor: o modelo com {{SEG}}, {{AGENT}}, {{LABEL}}, {{KIND}},
    {{KIND_LABEL}} e {{LANGUAGE}} preenchidos (no cabeçalho YAML os valores vão escapados para aspas duplas)."""
    cfg = sectors()[sid]
    if template is None:
        template = agent_template_path().read_text(encoding='utf-8')
    values = {'SEG': sid, 'AGENT': agent_name(sid), 'LABEL': (cfg.get('label') or '').strip() or sid,
              'KIND': canon_kind(cfg.get('kind')), 'KIND_LABEL': kind_label(cfg.get('kind')),
              'LANGUAGE': (cfg.get('language') or '').strip()}

    def fill(text, escape):
        def one(m):
            if m.group(1) not in values:
                die(f'{AGENT_TEMPLATE}: marcador desconhecido {m.group(0)} (válidos: '
                    + ', '.join('{{' + k + '}}' for k in values) + ').')
            return escape(values[m.group(1)])
        return re.sub(r'\{\{(\w+)\}\}', one, text)

    head = re.match(r'(---\n.*?\n---\n)(.*)\Z', template, re.S)
    if head:
        return fill(head.group(1), _yaml_text) + fill(head.group(2), str)
    return fill(template, str)


def _cmd_agents(write):
    template = agent_template_path().read_text(encoding='utf-8')
    pasta = workspace() / '.claude' / 'agents'
    wanted = {}
    for sid in sector_ids():
        name = agent_name(sid)
        if not AGENT_NAME_RX.match(name):
            die(f'sectors.{sid}.agent inválido ({name!r}): use só letras, números, - e _.')
        if name in wanted:
            die(f'Os setores {wanted[name]} e {sid} usam o mesmo agente ({name}): dê um sectors.<setor>.agent a cada um.')
        wanted[name] = sid
    if not wanted:
        print('Nenhum setor em sectors: nada a gerar.')
    pendentes = 0
    for name, sid in wanted.items():
        path = pasta / f'{name}.md'
        text = render_agent(sid, template)
        old = path.read_text(encoding='utf-8') if path.is_file() else None
        if old == text:
            estado = 'sem mudança'
        else:
            pendentes += 1
            estado = ('criado' if write else 'seria criado') if old is None else ('atualizado' if write else 'seria atualizado')
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8', newline='\n')
        print(f'{estado}: .claude/agents/{name}.md (setor {sid})')
    orfaos = sorted(p.name for p in pasta.glob('batalhao-*.md')
                    if p.stem not in wanted and p.stem not in AGENTS_FORA_DOS_SETORES) if pasta.is_dir() else []
    for nome in orfaos:
        print(f'sem setor: .claude/agents/{nome} (nenhum setor de config/plus.json usa este agente; '
              f'nada foi apagado: remova à mão se não for mais usar)')
    if pendentes and not write:
        print('Nada foi gravado. Para gravar, rode o mesmo comando com --write '
              '(python3 scripts/plus_config.py agents --write).')
    return 0


def main(argv):
    argv = list(argv)
    if '--config' in argv:
        i = argv.index('--config')
        if i + 1 >= len(argv):
            print(__doc__)
            return 1
        use_config(argv[i + 1])
        del argv[i:i + 2]
    cmd = argv[0] if argv else ''
    if cmd == 'show':
        print(json.dumps(load(), ensure_ascii=False, indent=2))
    elif cmd == 'get' and len(argv) == 2:
        value = get(argv[1], '')
        print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    elif cmd == 'sectors':
        for sid, cfg in sectors().items():
            print(f"{sid} | {canon_kind(cfg.get('kind'))} | {cfg.get('language')} | {agent_name(sid)} | {cfg.get('cv_pdf')}")
    elif cmd == 'kinds':
        padrao = fallback_kind()
        for kid, cfg in kinds().items():
            regra = 'padrão (título que nenhum outro tipo pega)' if kid == padrao else cfg.get('title_regex')
            print(f'{kid} | {kind_label(kid)} | max_years {max_years(kid)} | {regra}')
    elif cmd == 'classify' and len(argv) in (2, 3):
        title, url = argv[1], argv[2] if len(argv) == 3 else ''
        kind, lang = kind_of(title), language_of(title, url)
        print(f'tipo: {kind} ({kind_label(kind)}) | idioma: {lang} | setor: {sector_for(kind, lang) or "nenhum"}')
        if is_senior_title(title):
            print('título acima do nível (gates.senior_title_regex)')
        if is_excluded_title(title):
            print('título excluído (gates.excluded_title_regex)')
    elif cmd == 'check':
        return _cmd_check()
    elif cmd == 'email':
        print(require_email('enviar emails para você mesmo'))
    elif cmd == 'agents' and set(argv[1:]) <= {'--write'}:
        return _cmd_agents('--write' in argv[1:])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
