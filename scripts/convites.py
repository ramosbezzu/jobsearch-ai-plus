#!/usr/bin/env python3
"""Alerta de convites abertos (teste, entrevista, video, questionario).

Uso (rodar da raiz do repo):
  python3 scripts/convites.py            # lista os abertos, do mais atrasado ao mais novo, e o resumo dos perdidos
  python3 scripts/convites.py --hook     # saida JSON para o hook SessionStart do Claude Code (aviso na abertura da sessao)
  python3 scripts/convites.py feito "Empresa Exemplo"     # marca como feito (tambem: perdido, recusado, aberto)

Fonte: diario/convites.json, mantido pelo /diario:
  {"convites": [{"empresa", "vaga", "etapa", "link", "recebido": "AAAA-MM-DD", "prazo": "AAAA-MM-DD ou vazio",
                 "status": "aberto|feito|perdido|recusado", "tipo": "estagio (opcional)"}]}
Convite sem prazo no email ganha prazo de 3 dias. Sem o arquivo, nao ha convites registrados (o hook fica em silencio).
Hook (settings.json): python3 "$CLAUDE_PROJECT_DIR/scripts/convites.py" --hook
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plus_config as pc  # noqa: E402

ARQ = pc.WS / 'diario' / 'convites.json'
PRAZO_PADRAO = 3


def carregar():
    if not ARQ.exists():
        return {'convites': []}
    return json.loads(ARQ.read_text(encoding='utf-8'))


def abertos(dados, hoje):
    out = []
    for c in dados['convites']:
        if c['status'] != 'aberto':
            continue
        rec = dt.date.fromisoformat(c['recebido'])
        prazo = dt.date.fromisoformat(c['prazo']) if c.get('prazo') else rec + dt.timedelta(days=PRAZO_PADRAO)
        out.append((prazo, (hoje - rec).days, c))
    return sorted(out, key=lambda t: t[0])


def linhas(dados, hoje):
    res = []
    for prazo, dias, c in abertos(dados, hoje):
        falta = (prazo - hoje).days
        sit = f'ATRASADO {-falta}d' if falta < 0 else ('VENCE HOJE' if falta == 0 else f'faltam {falta}d')
        res.append(f"[{sit}] {c['empresa']} | {c['vaga']} | {c['etapa']} | recebido ha {dias}d | {c['link']}")
    return res


def main():
    hoje = pc.today_date()
    if len(sys.argv) >= 3 and sys.argv[1] in ('feito', 'perdido', 'recusado', 'aberto'):
        if not ARQ.exists():
            print('diario/convites.json ainda não existe: nenhum convite registrado.')
            return
        dados = carregar()
        alvo = sys.argv[2].lower()
        n = 0
        for c in dados['convites']:
            if alvo in c['empresa'].lower() and c['status'] != sys.argv[1]:
                c['status'] = sys.argv[1]
                c['atualizado'] = hoje.isoformat()
                n += 1
        ARQ.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'{n} convite(s) marcados como {sys.argv[1]}')
        return
    if '--hook' in sys.argv:
        try:  # o hook de abertura de sessao nunca pode quebrar a sessao
            ls = linhas(carregar(), hoje)
        except (OSError, ValueError, KeyError, TypeError):
            return
        if ls:
            msg = f'CONVITES ABERTOS ({len(ls)}), fazer antes de qualquer candidatura nova:\n' + '\n'.join(ls)
            print(json.dumps({'systemMessage': msg,
                              'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': msg}},
                             ensure_ascii=False))
        return
    dados = carregar()
    ls = linhas(dados, hoje)
    print(f'Convites abertos: {len(ls)}')
    for l in ls:
        print('  ' + l)
    cont = {}
    for c in dados['convites']:
        cont[c['status']] = cont.get(c['status'], 0) + 1
    print('Historico: ' + ', '.join(f'{k} {v}' for k, v in sorted(cont.items())))


if __name__ == '__main__':
    main()
