#!/usr/bin/env python3
"""Teste de consistência da Central Financeira.

ATENÇÃO: usa um CENÁRIO SINTÉTICO de teste (valores redondos e inventados
para conferência de cálculo). Nada aqui representa dados reais. Tudo é gravado
numa pasta temporária; a planilha de trabalho em central/dados/ não é tocada.

Verifica:
  1. o motor Python calcula os valores esperados à mão;
  2. (se o LibreOffice estiver instalado) as FÓRMULAS da planilha, recalculadas,
     chegam aos mesmos números do motor;
  3. importação de fatura (lote) é idempotente e cria parcelamentos;
  4. pacote para o app não reexporta o que veio do app.

Uso: python3 central/testes/teste_central.py [--sem-libreoffice]
"""
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from openpyxl import load_workbook  # noqa: E402

from cfin import config as C  # noqa: E402
from cfin import importadores as I  # noqa: E402
from cfin import motor as M  # noqa: E402
from cfin import planilha as P  # noqa: E402
from cfin import relatorios as R  # noqa: E402

D = dt.date
REF = D(2027, 1, 15)
falhas = []


def check(nome, obtido, esperado, tol=0.01):
    ok = abs((obtido or 0) - esperado) <= tol
    print(f"  {'✓' if ok else '✗'} {nome}: {obtido} (esperado {esperado})")
    if not ok:
        falhas.append(nome)


def montar(path):
    P.gerar(path)
    wb = load_workbook(path)
    ws = wb[C.ABAS["cat"]]
    for r in range(5, 5 + len(C.PARAMETROS)):
        if ws.cell(row=r, column=1).value == "DATA_REF":
            ws.cell(row=r, column=3, value=REF)
        if ws.cell(row=r, column=1).value == "SALDO_INICIAL":
            ws.cell(row=r, column=3, value=5000)
    add = P.inserir
    add(wb, "rec", dict(id="R1", centro="Escritório", tipo="Honorários contratuais", cliente="Teste A",
                        vcontr=3000, dprev=D(2026, 12, 10), vrec=3000, drec=D(2026, 12, 12)))
    add(wb, "rec", dict(id="R2", centro="Escritório", tipo="Honorários de êxito", cliente="Teste B",
                        vcontr=10000, dprev=D(2027, 2, 10), prob="Alta"))
    add(wb, "rec", dict(id="R3", centro="Escritório", tipo="Honorários contratuais", cliente="Teste C",
                        vcontr=2000, dprev=D(2027, 1, 5)))
    add(wb, "rec", dict(id="R4", centro="Pessoal", tipo="Distribuição do escritório (pró-labore/lucros)",
                        vcontr=1500, dprev=D(2026, 12, 20), vrec=1500, drec=D(2026, 12, 20)))
    add(wb, "rec", dict(id="R5", centro="Escritório", tipo="Consultas", cliente="Teste D", vcontr=1000,
                        dprev=D(2027, 1, 20), vrec=400, drec=D(2027, 1, 14)))
    add(wb, "pes", dict(id="D1", data=D(2026, 12, 5), desc="Mercado teste", cat="Supermercado", tipo="Compra",
                        forma="Pix", vtotal=500, status="Pago"))
    add(wb, "pes", dict(id="D2", data=D(2026, 12, 20), desc="Restaurante teste", cat="Restaurantes", tipo="Compra",
                        forma="Crédito", conta="CardX", vtotal=200, venc=D(2027, 1, 5), status="Pendente",
                        mesfat=D(2027, 1, 1)))
    add(wb, "pes", dict(id="D3", data=D(2026, 12, 28), desc="Juros rotativo", cat="Juros", tipo="Juros",
                        forma="Crédito", conta="CardX", vtotal=50, venc=D(2027, 1, 5), status="Pendente",
                        mesfat=D(2027, 1, 1)))
    add(wb, "pes", dict(id="D4", data=D(2026, 12, 6), desc="Pagamento fatura", cat="Cartões de crédito",
                        tipo="Pagamento de fatura", forma="Pix", vtotal=999, status="Pago"))
    add(wb, "esc", dict(id="E1", data=D(2026, 12, 10), desc="Meta ads teste", cat="Meta Ads", tipo="Compra",
                        forma="Pix", vtotal=300, status="Pago"))
    add(wb, "esc", dict(id="E2", data=D(2026, 12, 20), desc="Pró-labore", cat="Pró-labore", tipo="Outro",
                        forma="Pix", vtotal=1500, status="Pago"))
    add(wb, "esc", dict(id="E3", data=D(2026, 11, 15), desc="Notebook 2/5", cat="Equipamentos", tipo="Parcela",
                        forma="Crédito", conta="CardX", parc="2/5", vtotal=100, venc=D(2027, 1, 5),
                        status="Pendente", mesfat=D(2027, 1, 1), grupo="P1"))
    add(wb, "fil", dict(id="F1", data=D(2027, 1, 10), desc="Escola teste", cat="Escola e educação", tipo="Conta fixa",
                        forma="Boleto", vtotal=800, status="Pago", vinc="FX1"))
    add(wb, "car", dict(nome="CardX", centro="Pessoal", limite=5000, fech=28, venc=5, ultfat=D(2027, 1, 1)))
    add(wb, "par", dict(id="P1", credor="CardX", desc="Notebook", centro="Escritório", n=5, vparc_in=100,
                        vtotal=500, mes1=D(2026, 12, 1), status="Ativo"))
    add(wb, "div", dict(id="V1", credor="Banco teste", tipo="Empréstimo pessoal", centro="Pessoal",
                        origem="Cobertura de atraso de recebimentos", vorig=4000, taxa=0.05, n=10, vparc=500,
                        mes1=D(2026, 11, 1), pagas=2, status="Ativa"))
    add(wb, "fix", dict(id="FX1", desc="Escola", centro="Filho", cat="Escola e educação", valor=800, dia=10,
                        ini=D(2026, 12, 1), ativa="S"))
    add(wb, "fix", dict(id="FX2", desc="Internet", centro="Pessoal", cat="Internet", valor=100, dia=15, ativa="S"))
    add(wb, "invmov", dict(id="I1", data=D(2027, 1, 10), tipo="Aporte", classe="Regra 18%", produto="Teste",
                           valor=300, autor="S"))
    wb.save(path)


ESPERADO = {
    D(2026, 12, 1): dict(entradas=3000, a_receber=0, pagas=800, pendentes=0, fixas=0, parcelas=0, dividas=0,
                         saidas=800, investimentos=0, saldo_final=7200),
    D(2027, 1, 1): dict(entradas=400, a_receber=600, pagas=800, pendentes=350, fixas=100, parcelas=0, dividas=500,
                        saidas=1750, investimentos=300, saldo_final=6150),
    D(2027, 2, 1): dict(entradas=0, a_receber=10000, pagas=0, pendentes=0, fixas=900, parcelas=100, dividas=500,
                        saidas=1500, investimentos=0, saldo_final=14650),
}
COL_FLUXO = dict(entradas=3, a_receber=4, pagas=5, pendentes=6, fixas=7, parcelas=8, dividas=9, saidas=10,
                 investimentos=11, saldo_final=13)


def main():
    usar_lo = "--sem-libreoffice" not in sys.argv and shutil.which("soffice")
    tmp = Path(tempfile.mkdtemp(prefix="cfin-teste-"))
    arq = tmp / "teste.xlsx"
    montar(arq)
    wb = load_workbook(arq)
    d = M.carregar(wb)
    print("1) Motor Python")
    fl = {f["mes"]: f for f in M.fluxo(d)}
    for m, esp in ESPERADO.items():
        for k, v in esp.items():
            check(f"fluxo {m:%m/%Y} {k}", fl[m][k], v)
    r18 = {x["mes"]: x for x in M.regra18(d)}
    check("18% dez destinado", r18[D(2026, 12, 1)]["destinado"], 540)
    check("18% jan disponível acumulado", r18[D(2027, 1, 1)]["disponivel"], 312)
    check("premiação dez", next(x for x in M.premiacoes(d) if x["mes"] == D(2026, 12, 1))["referencia"], 100)
    e = M.endividamento(d)
    check("faturas abertas", e["faturas_abertas"], 350)
    check("parcelas futuras", e["parcelas_futuras"], 300)
    check("dívidas", e["dividas"], 4000)
    check("juros/mês", e["juros_mes"], 200)
    sit = {r["id"]: r["sit"] for r in d.receitas}
    print("  situações:", sit)
    if sit != {"R1": "Recebido", "R2": "Previsto", "R3": "Atrasado", "R4": "Recebido", "R5": "Recebido parcial"}:
        falhas.append("situações de receita")
    comp = M.avaliar_compra(d, 3000, 10)
    print(f"  compra 3000 em 10x -> {comp['cor']}: {comp['motivos_vermelho'] + comp['motivos_amarelo']}")
    if comp["cor"] != "VERMELHO":  # há dívida a 5% a.m. (> limiar 3%)
        falhas.append("avaliação de compra")

    if usar_lo:
        print("2) Fórmulas da planilha recalculadas no LibreOffice")
        out = tmp / "out"
        subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx:Calc MS Excel 2007 XML",
                        "--outdir", str(out), str(arq)], check=True, capture_output=True, timeout=300)
        wv = load_workbook(out / arq.name, data_only=True)
        ws = wv[C.ABAS["fluxo"]]
        linhas = {ws.cell(row=r, column=1).value.date(): r for r in range(5, 5 + C.N_MESES)}
        for m, esp in ESPERADO.items():
            for k, v in esp.items():
                check(f"planilha {m:%m/%Y} {k}", ws.cell(row=linhas[m], column=COL_FLUXO[k]).value, v)
        wi = wv[C.ABAS["inv"]]
        check("planilha 18% jan disponível", wi.cell(row=linhas[D(2027, 1, 1)], column=8).value, 312)
        wd = wv[C.ABAS["dash"]]
        check("dashboard endividamento total", wd["H12"].value, 4650)
        wr = wv[C.ABAS["rec"]]
        sits = [wr.cell(row=r, column=15).value for r in range(5, 10)]
        print("  situações planilha:", sits)
        if sits != ["Recebido", "Previsto", "Atrasado", "Recebido", "Recebido parcial"]:
            falhas.append("situações (planilha)")
        erros = [(s.title, c.coordinate, c.value) for s in wv for row in s.iter_rows() for c in row
                 if isinstance(c.value, str) and (c.value.startswith("#") or c.value.startswith("Err:"))]
        print(f"  células com erro: {len(erros)} {erros[:5]}")
        if erros:
            falhas.append("erros de fórmula")

    print("3) Importação de fatura (lote) idempotente")
    lote = dict(cartao="CardY", mes_fatura="2027-02", vencimento="2027-02-05", total_fatura=1171.5,
                centro_padrao="Pessoal", lancamentos=[
                    dict(data="2027-01-03", descricao="SUPERMERCADO TESTE", valor=250.0),
                    dict(data="2027-01-03", descricao="SUPERMERCADO TESTE", valor=250.0),  # compra repetida legítima
                    dict(data="2027-01-04", descricao="FACEBK *ADS", valor=400.0),
                    dict(data="2026-11-10", descricao="LOJA TESTE PARC 03/10", valor=120.0),
                    dict(data="2027-01-05", descricao="IOF COMPRA INTERNACIONAL", valor=1.5),
                    dict(data="2027-01-06", descricao="ESTABELECIMENTO DESCONHECIDO", valor=150.0),
                ])
    r1 = I.importar_lote_fatura(wb, lote)
    r2 = I.importar_lote_fatura(wb, lote)
    check("importados na 1ª vez", r1["importados"], 6)
    check("importados na 2ª vez (idempotente)", r2["importados"], 0)
    check("parcelamento criado", r1["parcelas_novas"], 1)
    check("pendentes de classificação (loja e estabelecimento desconhecidos)", r1["pendentes"], 2)
    check("custos financeiros", r1["custos_financeiros"], 1.5)
    d2 = M.carregar(wb)
    p = next(x for x in d2.parcel if x["credor"] == "CardY")
    check("1ª parcela em 12/2026", (p["mes1"] - D(2026, 12, 1)).days, 0)
    pac = R.pacote_para_app(d2)
    check("pacote p/ app sem pagamentos de fatura", sum(1 for l in pac["lancamentos"] if l.get("natureza") == "Pagamento de fatura"), 0)
    fech = R.fechamento(d2, D(2027, 1, 1))
    if "Plano de ação" not in fech:
        falhas.append("fechamento")
    P.salvar(wb, tmp / "salvo.xlsx")
    print(f"\nArquivos de teste em {tmp}")
    print("RESULTADO:", "OK" if not falhas else f"{len(falhas)} FALHA(S): {falhas}")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
