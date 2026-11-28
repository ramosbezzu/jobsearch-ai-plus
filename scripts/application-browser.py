#!/usr/bin/env python3
"""Usa o Playwright CLI já instalado (sem baixar pacotes e sem registrar segredos).

Uso (rodar da raiz do repo): python3 scripts/application-browser.py <comando do playwright-cli> ...
  code-file <arquivo.js>        roda o código do arquivo no navegador (run-code)
  secret-fill password-inputs   preenche os campos de senha visíveis; a senha vem do terminal (getpass) ou do stdin
  secret-fill "<rótulo>"        preenche o campo de texto com esse nome; a senha não vai para arquivo, log, histórico do
                                shell nem para a linha de comando que você digita (ela segue uma vez para o processo local
                                do Playwright, e por um instante aparece na lista de processos desta máquina)

A sessão do navegador é `applications` (ou a de APPLICATION_BROWSER_SESSION; o batalhão usa batalhao-<agente>).
O playwright-cli.js é procurado em PLAYWRIGHT_CLI_JS e no cache do npx (~/.npm/_npx/*/node_modules/@playwright/cli/).
Se não houver, rode `npx @playwright/cli --help` uma vez para colocá-lo no cache.
O estado salvo da sessão fica em output/private/ (veja scripts/application-session.py).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

SESSAO_PADRAO = 'applications'
browser_workdir = pc.WS
cli = pc.find_playwright_cli()
sessao = os.environ.get('APPLICATION_BROWSER_SESSION', SESSAO_PADRAO)
args = sys.argv[1:]
if args and args[0] == 'code-file':
    args = ['run-code', Path(args[1]).read_text()]
elif args and args[0] == 'secret-fill':
    # O segredo vem de um pipe ou de entrada interativa, nunca de arquivo nem de argv.
    import getpass
    secret = getpass.getpass('Senha: ') if sys.stdin.isatty() else sys.stdin.read().rstrip('\n')
    if args[1] == 'password-inputs':
        code = 'async (page) => { let filled=0; for (const frame of page.frames()) { for (const input of await frame.locator("input[type=password]").all()) { if (await input.isVisible()) { await input.fill(' + json.dumps(secret) + '); filled++; } } } if (!filled) throw new Error("No visible password input"); }'
    else:
        code = 'async (page) => { await page.getByRole("textbox", {name: ' + json.dumps(args[1]) + ', exact: true}).fill(' + json.dumps(secret) + '); }'
    result = subprocess.run(['node', str(cli), '-s=' + sessao, 'run-code', code], cwd=browser_workdir, capture_output=True, text=True)
    print('Senha preenchida.' if result.returncode == 0 and '### Error' not in result.stdout else 'Falha ao preencher a senha; inspecione o formulário.')
    raise SystemExit(result.returncode or int('### Error' in result.stdout))
result = subprocess.run(['node', str(cli), '-s=' + sessao, *args], cwd=browser_workdir, capture_output=True, text=True)
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
raise SystemExit(result.returncode or int('### Error' in result.stdout))
