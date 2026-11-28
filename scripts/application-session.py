#!/usr/bin/env python3
"""Preserva e retoma a sessão de navegador autorizada pelo candidato, sem expor cookies.

Uso (rodar da raiz do repo): python3 scripts/application-session.py login [--headed]|save|resume|status
  login    cria (ou reabre) o PERFIL MESTRE do navegador em output/private/chromium-profile para você entrar uma vez
           nos portais (LinkedIn, Gupy etc.). Headless por padrão: use `python3 scripts/batalhao.py painel` para ver e
           assumir a aba; com --headed abre uma janela de verdade (precisa de display)
  save     salva o estado do navegador aberto (cookies e storage) em output/private/applications-session.json
  resume   reaproveita o navegador aberto; se não houver, reabre o perfil mestre e carrega o estado salvo (se existir)
  status   mostra se há navegador vivo, se há estado salvo e quantos cookies/origens ele tem (sem exibir valores)

Primeiro login (uma vez só):
  npx @playwright/cli --help && npx playwright install chromium     # coloca a CLI e o Chromium no cache
  python3 scripts/application-session.py login                       # abre o perfil mestre, sessão `applications`
  python3 scripts/batalhao.py painel                                 # imprime http://localhost:9323: assuma a aba e faça os logins
  python3 scripts/application-session.py save                        # guarda o estado
  python3 scripts/application-browser.py close                       # fecha e grava o perfil em disco
  python3 scripts/batalhao.py painel fechar
Depois disso, `python3 scripts/batalhao.py browser-open <agente>` copia o perfil mestre para
output/private/profiles/batalhao-<agente> na primeira vez (o mestre nunca é alterado pelos agentes).
Tudo fica em output/private/ (fora do git, permissões restritas). Os portais ainda podem expirar o login ou pedir verificação.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

ROOT = pc.WS
PRIVATE = pc.private_dir()
STATE = PRIVATE / 'applications-session.json'
MASTER = PRIVATE / 'chromium-profile'
BROWSER = Path(__file__).resolve().parent / 'application-browser.py'
parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('action', choices=['login', 'save', 'resume', 'status'])
parser.add_argument('--headed', action='store_true', help='login: abre uma janela de verdade em vez de headless')
args = parser.parse_args()


def run(*arguments):
    return subprocess.run([sys.executable, str(BROWSER), *map(str, arguments)], cwd=ROOT, capture_output=True, text=True)


def abrir_mestre(headless=True):
    """Abre o Chromium com o perfil mestre persistente. Devolve None se deu certo ou a mensagem de erro."""
    executable = pc.find_chromium()
    if not executable:
        return 'Chromium do Playwright não encontrado. Instale com `npx playwright install chromium`.'
    configuration = PRIVATE / 'browser.config.json'
    configuration.write_text(json.dumps({'browser': {'browserName': 'chromium', 'launchOptions': {'executablePath': str(executable), 'headless': headless}}}))
    configuration.chmod(0o600)
    result = run('open', 'about:blank', '--config', configuration, '--persistent', '--profile', MASTER, '--idle-timeout', '0')
    if result.returncode:
        return 'Não consegui abrir o navegador. ' + (result.stdout + result.stderr)[-300:]
    return None


if args.action == 'login':
    if run('tab-list').returncode == 0:
        print('Já existe um navegador aberto na sessão `applications`; faça o login nele.')
    else:
        erro = abrir_mestre(headless=not args.headed)
        if erro:
            raise SystemExit(erro)
        print(f'Perfil mestre aberto ({MASTER.relative_to(ROOT)}).')
    if not args.headed:
        print('Headless: rode `python3 scripts/batalhao.py painel`, abra o link, assuma a aba e entre nos portais.')
    print('Quando terminar: `python3 scripts/application-session.py save` e `python3 scripts/application-browser.py close`.')
elif args.action == 'save':
    result = run('state-save', STATE)
    if result.returncode:
        raise SystemExit('Não consegui salvar a sessão do navegador. Mantenha o navegador atual aberto (login abre um).')
    STATE.chmod(0o600)
    print('Sessão salva em modo privado; cookies e valores de storage não são exibidos.')
elif args.action == 'status':
    print('Navegador vivo disponível:', run('tab-list').returncode == 0)
    print('Perfil mestre existe:', MASTER.is_dir())
    print('Estado salvo existe:', STATE.is_file())
    if STATE.is_file():
        data = json.loads(STATE.read_text())
        print('Permissões do arquivo:', oct(STATE.stat().st_mode & 0o777))
        print('Cookies salvos:', len(data.get('cookies', [])))
        print('Origens de storage salvas:', len(data.get('origins', [])))
elif args.action == 'resume':
    if run('tab-list').returncode == 0:
        print('Reaproveitando o navegador aberto. Nenhuma limpeza de cookie, cache ou perfil foi feita.')
        raise SystemExit()
    if not STATE.is_file() and not MASTER.is_dir():
        raise SystemExit('Nenhuma sessão salva nem perfil mestre. Rode `python3 scripts/application-session.py login` e entre nos portais uma vez.')
    erro = abrir_mestre()
    if erro:
        raise SystemExit(erro + ' O estado existente foi preservado.')
    if STATE.is_file():
        result = run('state-load', STATE)
        if result.returncode:
            raise SystemExit('Navegador aberto, mas a restauração da sessão falhou. O estado existente foi preservado.')
    print('Sessão do navegador restaurada. Os portais ainda podem expirar logins ou exigir verificação.')
