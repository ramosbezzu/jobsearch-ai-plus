#!/usr/bin/env python3
"""Equivalencia CLT x PJ (regras de 2026), para a politica salarial do batalhao.

Uso (rodar da raiz do repo):
  python3 scripts/clt_pj.py 6000                 # PJ mensal equivalente a CLT R$ 6.000
  python3 scripts/clt_pj.py 6000 --beneficios 800 --ferias-pj
  python3 scripts/clt_pj.py --tabela             # tabela de R$ 4.000 a 10.000

Premissas (aproximadas, para pretensao; nao e consultoria contabil):
- CLT: 12 salarios + 13o + 1/3 de ferias, liquidos de INSS e IRRF 2026; FGTS 8% conta
  como dinheiro; beneficios (VR/VA, plano de saude) entram pelo valor mensal informado.
- PJ: Simples Nacional, Anexo III via Fator R (pro-labore = 28% do faturamento),
  INSS 11% sobre o pro-labore (ate o teto), IRRF 2026 sobre o pro-labore, contador mensal.
  Desenvolvimento de software nao cabe em MEI.
- --ferias-pj: o PJ tira 30 dias por ano sem receber (11 meses faturados).
"""
import argparse

SAL_MIN = 1621.00
INSS_FAIXAS = [(1621.00, .075), (2902.84, .09), (4354.27, .12), (8475.55, .14)]
TETO_INSS = 8475.55
IR_FAIXAS = [(2428.80, 0, 0), (2826.65, .075, 182.16), (3751.05, .15, 394.16),
             (4664.68, .225, 675.49), (float('inf'), .275, 908.73)]
SIMPLES_III = [(180000, .06, 0), (360000, .112, 9360), (720000, .135, 17640),
               (1800000, .16, 35640)]


def inss_clt(salario):
    total, piso = 0.0, 0.0
    for teto, aliq in INSS_FAIXAS:
        if salario > piso:
            total += (min(salario, teto) - piso) * aliq
        piso = teto
    return total


def irrf(bruto, inss):
    base = bruto - max(inss, 607.20)  # desconto simplificado quando for maior
    imposto = 0.0
    for teto, aliq, ded in IR_FAIXAS:
        if base <= teto:
            imposto = max(base * aliq - ded, 0)
            break
    if bruto <= 5000:
        reducao = min(312.89, imposto)
    elif bruto <= 7350:
        reducao = max(978.62 - 0.133145 * bruto, 0)
    else:
        reducao = 0
    return max(imposto - reducao, 0)


def clt_anual(salario, beneficios):
    inss = inss_clt(salario)
    liquido = salario - inss - irrf(salario, inss)
    return liquido * (13 + 1 / 3) + 0.08 * salario * (13 + 1 / 3) + 12 * beneficios


def pj_liquido_mensal(fat, contador):
    rbt12 = fat * 12
    for teto, aliq, ded in SIMPLES_III:
        if rbt12 <= teto:
            break
    das = (rbt12 * aliq - ded) / 12  # acima da última faixa usa a última (aproximação)
    pro_labore = max(0.28 * fat, SAL_MIN)
    inss = 0.11 * min(pro_labore, TETO_INSS)
    return fat - das - inss - irrf(pro_labore, inss) - contador


def pj_equivalente(salario, beneficios, contador, meses_pj):
    alvo = clt_anual(salario, beneficios)
    lo, hi = 0.0, salario * 4
    for _ in range(60):
        mid = (lo + hi) / 2
        if pj_liquido_mensal(mid, contador) * meses_pj < alvo:
            lo = mid
        else:
            hi = mid
    return hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('clt', nargs='?', type=float)
    ap.add_argument('--beneficios', type=float, default=1200, help='VR/VA + plano de saude por mes (padrao 1200)')
    ap.add_argument('--contador', type=float, default=300)
    ap.add_argument('--ferias-pj', action='store_true', help='PJ fatura 11 meses (30 dias de folga sem receber)')
    ap.add_argument('--tabela', action='store_true')
    a = ap.parse_args()
    meses = 11 if a.ferias_pj else 12
    valores = range(4000, 10001, 500) if a.tabela or a.clt is None else [a.clt]
    print(f'beneficios CLT R$ {a.beneficios:.0f}/mes, contador R$ {a.contador:.0f}/mes, PJ fatura {meses} meses')
    print('CLT bruto | PJ equivalente | fator')
    for s in valores:
        pj = pj_equivalente(s, a.beneficios, a.contador, meses)
        print(f'{s:9.0f} | {pj:14.0f} | {pj / s:.2f}')


if __name__ == '__main__':
    main()
