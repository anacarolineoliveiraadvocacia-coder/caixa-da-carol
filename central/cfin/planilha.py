"""Gera a CENTRAL_FINANCEIRA_2027.xlsx e faz a leitura/gravação dos dados.

A planilha é o banco de dados central. Regras de integridade aplicadas aqui:
  * só se ACRESCENTAM linhas; nenhuma função apaga lançamentos;
  * alterações em linhas existentes passam por `atualizar`, que grava o valor
    anterior e o novo na aba 21 (log de alterações);
  * antes de cada gravação a versão anterior é copiada para dados/backups/.
"""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from . import config as C

# ---------------------------------------------------------------------------
# Estilo
# ---------------------------------------------------------------------------
COR = {
    "marca": "0F766E", "pessoal": "0EA5E9", "filho": "F59E0B", "escritorio": "7C3AED",
    "cab": "1E293B", "entrada": "FFFFFF", "formula": "F1F5F9", "titulo": "0F172A",
    "verde": "DCFCE7", "amarelo": "FEF3C7", "vermelho": "FEE2E2",
}
F_TIT = Font(name="Calibri", size=16, bold=True, color=COR["titulo"])
F_SUB = Font(name="Calibri", size=10, italic=True, color="64748B")
F_CAB = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
F_BOLD = Font(bold=True)
FILL_CAB = PatternFill("solid", fgColor=COR["cab"])
FILL_FORM = PatternFill("solid", fgColor=COR["formula"])
FILL_KPI = PatternFill("solid", fgColor="F8FAFC")
FILL_SEC = PatternFill("solid", fgColor="E2E8F0")
BORDA = Border(bottom=Side(style="thin", color="CBD5E1"))
CENTRO_COR = {"pes": COR["pessoal"], "fil": COR["filho"], "esc": COR["escritorio"]}


def L(n: int) -> str:
    return get_column_letter(n)


def letras(cols) -> dict[str, str]:
    return {c[0]: L(i + 1) for i, c in enumerate(cols)}


def q(nome_aba: str) -> str:
    return "'" + nome_aba.replace("'", "''") + "'"


# ---------------------------------------------------------------------------
# Referências entre abas
# ---------------------------------------------------------------------------
def info(tkey):
    aba, cols, cab, cap = C.TABELAS[tkey]
    return C.ABAS[aba], cols, cab, cap


def rng(tkey: str, col: str) -> str:
    nome, cols, cab, cap = info(tkey)
    let = letras(cols)[col]
    return f"{q(nome)}!${let}${cab + 1}:${let}${cab + cap}"


def sumifs(tkey, val, crits):
    partes = [rng(tkey, val)]
    for col, crit in crits:
        partes += [rng(tkey, col), crit]
    return "SUMIFS(" + ",".join(partes) + ")"


EXCL = [("tipo", '"<>Pagamento de fatura"'), ("tipo", '"<>Transferência interna"')]


def sum3(val, crits, tabs=("pes", "fil", "esc"), sem_prolabore=False, extra_esc=None):
    """Soma nas três abas de despesas (já excluindo liquidações/transferências)."""
    out = []
    for t in tabs:
        cr = list(crits) + EXCL
        if t == "esc" and sem_prolabore:
            cr.append(("cat", '"<>Pró-labore"'))
        if t == "esc" and extra_esc:
            cr += extra_esc
        out.append(sumifs(t, val, cr))
    return "+".join(out)


def sum3_tipos(val, crits, tipos, tabs=("pes", "fil", "esc")):
    return "+".join(sumifs(t, val, list(crits) + [("tipo", f'"{tp}"')]) for t in tabs for tp in tipos)


def nao_lancado(id_rng, mes_expr):
    """Array (para SUMPRODUCT): 1 se o ID ainda não tem lançamento vinculado no mês."""
    cs = [f"COUNTIFS({rng(t, 'vinc')},{id_rng},{rng(t, 'mescx')},{mes_expr})" for t in ("pes", "fil", "esc")]
    return "((" + "+".join(cs) + ")=0)"


# ---------------------------------------------------------------------------
# Construção
# ---------------------------------------------------------------------------
def titulo(ws, texto, sub=None, cor=None):
    ws["A1"] = texto
    ws["A1"].font = Font(name="Calibri", size=16, bold=True, color=cor or COR["titulo"])
    if sub:
        ws["A2"] = sub
        ws["A2"].font = F_SUB
    ws.sheet_view.showGridLines = False


def cabecalho(ws, row, col0, headers, widths=None, fill=FILL_CAB):
    for i, h in enumerate(headers):
        c = ws.cell(row=row, column=col0 + i, value=h)
        c.font = F_CAB
        c.fill = fill
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        if widths:
            ws.column_dimensions[L(col0 + i)].width = widths[i]
    ws.row_dimensions[row].height = 32


def expandir(modelo: str, let: dict, row: int, cab: int, cap: int) -> str:
    out = modelo
    for k, v in sorted(let.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(f"[[{k}]]", f"${v}${cab + 1}:${v}${cab + cap}")
        out = out.replace(f"[{k}]", f"{v}{row}")
    return out


def formula_especial(tkey, chave, modelo, let, row):
    """Fórmulas que dependem de somas nas abas de despesas."""
    if modelo == "@ABERTO_CARTAO":
        return "=IF({n}=\"\",0,{s})".format(
            n=f"{let['nome']}{row}",
            s=sum3("valor", [("conta", f"{let['nome']}{row}"), ("status", '"Pendente"')]))
    if modelo.startswith("@FAT_TIPO:"):
        tipos = modelo.split(":", 1)[1]
        base = [("conta", f"{let['cartao']}{row}"), ("mesfat", f"{let['mes']}{row}")]
        if tipos == "*":
            s = sum3("valor", base)
        else:
            s = sum3_tipos("valor", base, tipos.split(","))
        return f"=IF({let['cartao']}{row}=\"\",0,{s})"
    # substitui referências a outras abas (@PAR_...)
    m = modelo
    m = m.replace("@PAR_SALDO_FUT", rng("par", "saldofut"))
    m = m.replace("@PAR_CREDOR", rng("par", "credor"))
    m = m.replace("@PAR_STATUS", rng("par", "status"))
    return m


def escrever_linha_formulas(ws, tkey, row):
    _, cols, cab, cap = info(tkey)
    let = letras(cols)
    for i, (k, _h, _w, tipo, extra) in enumerate(cols):
        cell = ws.cell(row=row, column=i + 1)
        if tipo == "f":
            f = formula_especial(tkey, k, extra, let, row) if extra.startswith("@") or "@" in extra else extra
            cell.value = expandir(f, let, row, cab, cap)
            cell.fill = FILL_FORM
        else:
            fmt = extra.get("fmt")
            if fmt:
                cell.number_format = fmt
        if tipo == "f":
            if k in ("mes", "mescx", "mesrec", "mesprev", "mesult", "excl"):
                cell.number_format = C.MES
            elif k in ("b18", "bpre", "ext", "sit", "dup", "chave", "prior", "rest", "ate", "atraso"):
                pass
            elif k in ("uso", "cet"):
                cell.number_format = C.PCT
            else:
                cell.number_format = C.BRL


def montar_tabela(wb, tkey, listas_categoria=None):
    nome, cols, cab, cap = info(tkey)
    ws = wb[nome]
    cabecalho(ws, cab, 1, [c[1] for c in cols], [c[2] for c in cols])
    let = letras(cols)
    for r in range(cab + 1, cab + cap + 1):
        escrever_linha_formulas(ws, tkey, r)
    # validações
    for k, _h, _w, tipo, extra in cols:
        if tipo != "in" or "lista" not in extra:
            continue
        lista = extra["lista"]
        if lista == "@CATEGORIA":
            lista = listas_categoria
        dv = DataValidation(type="list", formula1=lista, allow_blank=True,
                            showErrorMessage=(lista not in ("L_TIPO_LANC",)))
        dv.error = "Escolha um valor da lista (aba 19 - Categorias)."
        ws.add_data_validation(dv)
        dv.add(f"{let[k]}{cab + 1}:{let[k]}{cab + cap}")
    # filtros e congelamento
    ws.auto_filter.ref = f"A{cab}:{L(len(cols))}{cab + cap}"
    if tkey not in ("fat", "invmov"):
        ws.freeze_panes = ws.cell(row=cab + 1, column=2)
    # destaque de duplicidade / pendências
    if "dup" in let:
        ws.conditional_formatting.add(
            f"{let['dup']}{cab + 1}:{let['dup']}{cab + cap}",
            CellIsRule(operator="equal", formula=['"⚠ VERIFICAR"'],
                       fill=PatternFill("solid", fgColor=COR["vermelho"])))
    if "cat" in let and tkey in ("pes", "fil", "esc"):
        ws.conditional_formatting.add(
            f"{let['cat']}{cab + 1}:{let['cat']}{cab + cap}",
            CellIsRule(operator="equal", formula=[f'"{C.PENDENTE}"'],
                       fill=PatternFill("solid", fgColor=COR["amarelo"])))
    if "sit" in let:
        rg = f"{let['sit']}{cab + 1}:{let['sit']}{cab + cap}"
        for txt, cor in (("Atrasado", COR["amarelo"]), ("Inadimplente", COR["vermelho"]),
                         ("Recebido", COR["verde"])):
            ws.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=[f'"{txt}"'],
                                                         fill=PatternFill("solid", fgColor=cor)))
    return ws


def nome_def(wb, nome, ref):
    dn = DefinedName(nome, attr_text=ref)
    wb.defined_names[nome] = dn


# ---------------------------------------------------------------------------
# Aba 19 — parâmetros e listas
# ---------------------------------------------------------------------------
LISTAS = [
    ("L_CAT_PESSOAL", "Pessoal", C.CATEGORIAS["Pessoal"]),
    ("L_CAT_FILHO", "Filho", C.CATEGORIAS["Filho"]),
    ("L_CAT_ESCRITORIO", "Escritório", C.CATEGORIAS["Escritório"]),
    ("L_TIPO_LANC", "Tipo do lançamento", C.TIPOS_LANCAMENTO),
    ("L_NATUREZA", "Natureza", C.NATUREZAS),
    ("L_FORMA", "Forma de pagamento", C.FORMAS_PAGAMENTO),
    ("L_STATUS_DESP", "Status despesa", C.STATUS_DESPESA),
    ("L_ORIGEM_DIV", "Origem da dívida", C.ORIGENS_DIVIDA),
    ("L_CLASSIF", "Classificação", C.CLASSIFICACAO),
    ("L_ORIGEM_DADO", "Origem do dado", C.ORIGEM_DADO),
    ("L_SIT_REC", "Situação receita", C.SITUACOES_RECEITA),
    ("L_TIPO_REC", "Tipo de receita", [t[0] for t in C.TIPOS_RECEITA]),
    ("L_TIPO_DIV", "Tipo de dívida", C.TIPOS_DIVIDA_CAD),
    ("L_STATUS_DIV", "Status dívida", C.STATUS_DIVIDA),
    ("L_STATUS_PARC", "Status parcelamento", C.STATUS_PARCELAMENTO),
    ("L_STATUS_FAT", "Status fatura", C.STATUS_FATURA),
    ("L_MOV_INV", "Movimento invest.", C.TIPOS_MOV_INVEST),
    ("L_CLASSE_INV", "Finalidade invest.", C.CLASSES_INVEST),
    ("L_STATUS_PREMIO", "Status premiação", C.STATUS_PREMIO),
    ("L_SN", "S/N", C.SIM_NAO),
    ("L_ESSENCIAL", "Essencialidade", ["Essencial", "Importante", "Cortável"]),
    ("L_CENTRO", "Centro", C.CENTROS),
    ("L_CENTRO_REC", "Centro receita", ["Escritório", "Pessoal"]),
    ("L_VISAO", "Visão do dashboard", ["Consolidado"] + C.CENTROS),
]
LISTAS_LINHA = 26


def sincronizar_listas(wb):
    """Reescreve as listas padronizadas da aba 19 a partir do config (planilhas antigas
    ganham categorias novas sem perder dados) e redefine os nomes das listas."""
    ws = wb[C.ABAS["cat"]]
    r0 = LISTAS_LINHA
    cab = {ws.cell(row=r0, column=c).value: c for c in range(1, ws.max_column + 1)}
    for nome, rot, itens in LISTAS:
        col = cab.get(rot)
        if not col:
            continue
        r = r0 + 1
        while ws.cell(row=r, column=col).value not in (None, ""):
            ws.cell(row=r, column=col).value = None
            r += 1
        for j, it in enumerate(itens):
            ws.cell(row=r0 + 1 + j, column=col, value=it)
        if nome in wb.defined_names:
            del wb.defined_names[nome]
        nome_def(wb, nome, f"{q(ws.title)}!${L(col)}${r0 + 1}:${L(col)}${r0 + len(itens)}")


def montar_categorias(wb):
    ws = wb[C.ABAS["cat"]]
    titulo(ws, "19 · Categorias, listas e parâmetros",
           "Parâmetros em amarelo podem ser editados. As listas alimentam as validações de todas as abas.")
    cabecalho(ws, 4, 1, ["Parâmetro (nome)", "Descrição", "Valor", "Observação"], [22, 52, 16, 60])
    for i, (nome, rot, val, fmt, nota) in enumerate(C.PARAMETROS):
        r = 5 + i
        ws.cell(row=r, column=1, value=nome).font = F_BOLD
        ws.cell(row=r, column=2, value=rot)
        c = ws.cell(row=r, column=3, value=val)
        c.number_format = fmt
        c.fill = PatternFill("solid", fgColor="FEF9C3")
        ws.cell(row=r, column=4, value=nota).font = F_SUB
        nome_def(wb, nome, f"{q(ws.title)}!$C${r}")

    r0 = LISTAS_LINHA
    ws.cell(row=r0 - 1, column=1, value="LISTAS PADRONIZADAS").font = F_BOLD
    col = 1
    for nome, rot, itens in LISTAS:
        if nome == "L_TIPO_REC":
            col += 0
        cabecalho(ws, r0, col, [rot])
        ws.column_dimensions[L(col)].width = max(ws.column_dimensions[L(col)].width or 0, 22)
        for j, it in enumerate(itens):
            ws.cell(row=r0 + 1 + j, column=col, value=it)
        nome_def(wb, nome, f"{q(ws.title)}!${L(col)}${r0 + 1}:${L(col)}${r0 + len(itens)}")
        col += 1

    # Tabela de tipos de receita (regras de base 18%, premiação e externa)
    col += 1
    hdr = ["Tipo de receita", "Centro", "Entra na base 18%?", "Entra na base premiação?",
           "Receita externa?"]
    cabecalho(ws, r0, col, hdr)
    for j, t in enumerate(C.TIPOS_RECEITA):
        for k, v in enumerate(t):
            c = ws.cell(row=r0 + 1 + j, column=col + k, value=v)
            if k >= 2:
                c.fill = PatternFill("solid", fgColor="FEF9C3")
    for k in range(5):
        ws.column_dimensions[L(col + k)].width = 26 if k == 0 else 12
    # valida S/N
    dv = DataValidation(type="list", formula1="L_SN", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(f"{L(col + 2)}{r0 + 1}:{L(col + 4)}{r0 + len(C.TIPOS_RECEITA)}")
    # T_TIPO_REC: colunas tipo|centro|b18|bpre|ext -> VLOOKUP col 3/4/5
    nome_def(wb, "T_TIPO_REC",
             f"{q(ws.title)}!${L(col)}${r0 + 1}:${L(col + 4)}${r0 + len(C.TIPOS_RECEITA)}")
    ws.cell(row=r0 + len(C.TIPOS_RECEITA) + 2, column=col,
            value="Edite S/N para definir quais receitas entram na base dos 18% e da premiação.").font = F_SUB

    col += 6
    cabecalho(ws, r0, col, ["Probabilidade", "Fator"])
    for j, (p, f) in enumerate(C.PROBABILIDADES):
        ws.cell(row=r0 + 1 + j, column=col, value=p)
        ws.cell(row=r0 + 1 + j, column=col + 1, value=f).number_format = "0%"
    nome_def(wb, "L_PROB", f"{q(ws.title)}!${L(col)}${r0 + 1}:${L(col)}${r0 + len(C.PROBABILIDADES)}")
    nome_def(wb, "T_PROB", f"{q(ws.title)}!${L(col)}${r0 + 1}:${L(col + 1)}${r0 + len(C.PROBABILIDADES)}")
    ws.freeze_panes = "A5"


# ---------------------------------------------------------------------------
# Quadros mensais
# ---------------------------------------------------------------------------
MES_INI_ROW = 5


def linhas_meses(ws, row0=MES_INI_ROW, col=1):
    meses = C.meses_quadro()
    for i, m in enumerate(meses):
        c = ws.cell(row=row0 + i, column=col, value=m)
        c.number_format = "mmm/yyyy"
        c.font = F_BOLD
    return row0, row0 + len(meses) - 1


def preencher(ws, row, col, valor, fmt=C.BRL, fill=None):
    c = ws.cell(row=row, column=col, value=valor)
    c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def montar_fluxo(wb):
    ws = wb[C.ABAS["fluxo"]]
    titulo(ws, "11 · Fluxo de caixa consolidado (PF + PJ)",
           "Meses passados = realizado. A partir do mês de referência entram previsões e compromissos. "
           "Transferências internas, pagamentos de fatura e pró-labore não são contados duas vezes.")
    hdr = ["Mês", "Saldo inicial", "Entradas recebidas", "A receber (previsto)",
           "Saídas pagas", "Saídas lançadas pendentes", "Contas fixas a lançar",
           "Parcelas a vencer (cartão/carnê)", "Parcelas de dívidas", "Total de saídas",
           "Aportes líquidos em investimentos", "Resultado do mês", "Saldo final projetado",
           "Alerta"]
    cabecalho(ws, 4, 1, hdr, [11, 14, 14, 14, 14, 14, 14, 15, 14, 14, 15, 14, 15, 20])
    r1, r2 = linhas_meses(ws)
    fx, pr, dv, iv = "fix", "par", "div", "invmov"
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=N(SALDO_INICIAL)" if r == r1 else f"=M{r - 1}")
        ws.cell(row=r, column=3, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("ext", '"S"')]))
        ws.cell(row=r, column=4, value=f"=IF({A}<MES_REF,0,"
                + sumifs("rec", "saldo", [("mesprev", A), ("sit", '"Previsto"')]) + "+"
                + sumifs("rec", "saldo", [("mesprev", A), ("sit", '"Recebido parcial"')]) + ")")
        ws.cell(row=r, column=5, value="=" + sum3("valor", [("mescx", A), ("status", '"Pago"')], sem_prolabore=True))
        ws.cell(row=r, column=6, value="=" + sum3("valor", [("mescx", A), ("status", '"Pendente"')], sem_prolabore=True))
        ws.cell(row=r, column=7, value=(
            f"=IF({A}<MES_REF,0,SUMPRODUCT(({rng(fx, 'ativa')}=\"S\")*({rng(fx, 'ini')}<={A})"
            f"*((({rng(fx, 'fim')}=\"\")+({rng(fx, 'fim')}>={A}))>0)*({rng(fx, 'cat')}<>\"Pró-labore\")"
            f"*{nao_lancado(rng(fx, 'id'), A)}*{rng(fx, 'vcentro')}))"))
        ws.cell(row=r, column=8, value=(
            f"=IF({A}<MES_REF,0,SUMPRODUCT(({rng(pr, 'status')}=\"Ativo\")*({rng(pr, 'mes1')}<={A})"
            f"*({rng(pr, 'mesult')}>={A})*({rng(pr, 'excl')}<{A})*{nao_lancado(rng(pr, 'id'), A)}"
            f"*{rng(pr, 'vparc')}))"))
        ws.cell(row=r, column=9, value=(
            f"=IF({A}<MES_REF,0,SUMPRODUCT(({rng(dv, 'status')}=\"Ativa\")*({rng(dv, 'mes1')}<={A})"
            f"*({rng(dv, 'mesult')}>={A})*({rng(dv, 'excl')}<{A})*{nao_lancado(rng(dv, 'id'), A)}"
            f"*{rng(dv, 'vparc')}))"))
        ws.cell(row=r, column=10, value=f"=SUM(E{r}:I{r})")
        ws.cell(row=r, column=11, value="=" + sumifs(iv, "valor", [("mes", A), ("tipo", '"Aporte"')]) + "-"
                + sumifs(iv, "valor", [("mes", A), ("tipo", '"Resgate"')]))
        ws.cell(row=r, column=12, value=f"=C{r}+D{r}-J{r}-K{r}")
        ws.cell(row=r, column=13, value=f"=B{r}+L{r}")
        ws.cell(row=r, column=14, value=f'=IF(M{r}<0,"🔴 SALDO NEGATIVO",IF(L{r}<0,"🟡 Mês deficitário","🟢 OK"))')
        for c in range(2, 14):
            ws.cell(row=r, column=c).number_format = C.BRL
        ws.cell(row=r, column=1).fill = FILL_KPI
    ws.conditional_formatting.add(f"M{r1}:M{r2}", CellIsRule(operator="lessThan", formula=["0"],
                                                           fill=PatternFill("solid", fgColor=COR["vermelho"])))
    ws.conditional_formatting.add(f"A{r1}:N{r2}", FormulaRule(formula=[f"$A{r1}=MES_REF"],
                                                            font=Font(bold=True, color="0F766E")))
    nota = r2 + 2
    ws.cell(row=nota, column=1, value="Como ler:").font = F_BOLD
    for i, t in enumerate([
        "• 'Saldo inicial' do 1º mês vem do parâmetro SALDO_INICIAL (aba 19). Sem ele, o saldo absoluto fica incorreto; o resultado mensal continua válido.",
        "• 'Contas fixas a lançar' só conta contas da aba 09 que ainda NÃO têm lançamento vinculado (coluna 'ID vínculo') no mês.",
        "• 'Parcelas a vencer' ignora meses de faturas já importadas (coluna 'Última fatura importada' da aba 06), evitando contar a parcela duas vezes.",
        "• Limite de cartão NUNCA é tratado como dinheiro disponível.",
    ]):
        ws.cell(row=nota + 1 + i, column=1, value=t).font = F_SUB
    ws.freeze_panes = "B5"
    return r1, r2


def montar_projecao(wb):
    ws = wb[C.ABAS["proj"]]
    fl = q(C.ABAS["fluxo"])
    titulo(ws, "18 · Projeção financeira e calendário de compromissos",
           "Quanto já está comprometido em cada mês — mostra quando as despesas caem e a capacidade de investir volta.")
    hdr = ["Mês", "Faturas de cartão (lançadas)", "Parcelamentos e dívidas", "Despesas fixas",
           "Outras contas pendentes", "Total comprometido", "Recebimentos previstos",
           "Folga do mês (previsto − comprometido)", "Saldo projetado", "Alerta"]
    cabecalho(ws, 4, 1, hdr, [11, 16, 16, 14, 15, 16, 16, 18, 15, 20])
    r1, r2 = linhas_meses(ws)
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=" + sum3("valor", [("mescx", A), ("status", '"Pendente"'), ("forma", '"Crédito"')], sem_prolabore=True))
        ws.cell(row=r, column=3, value=f"={fl}!H{r}+{fl}!I{r}")
        ws.cell(row=r, column=4, value=f"={fl}!G{r}")
        ws.cell(row=r, column=5, value=f"=MAX(0,{fl}!F{r}-B{r})")
        ws.cell(row=r, column=6, value=f"=SUM(B{r}:E{r})")
        ws.cell(row=r, column=7, value=f"={fl}!D{r}")
        ws.cell(row=r, column=8, value=f"=G{r}-F{r}")
        ws.cell(row=r, column=9, value=f"={fl}!M{r}")
        ws.cell(row=r, column=10, value=f'=IF(A{r}<MES_REF,"(realizado)",IF(I{r}<0,"🔴 Caixa negativo",IF(H{r}<0,"🟡 Compromissos > previsto","🟢 OK")))')
        for c in range(2, 10):
            ws.cell(row=r, column=c).number_format = C.BRL
    ws.conditional_formatting.add(f"A{r1}:J{r2}", FormulaRule(formula=[f"$A{r1}=MES_REF"],
                                                            font=Font(bold=True, color="0F766E")))
    b = r2 + 3
    ws.cell(row=b - 1, column=1, value="PROJEÇÕES A PARTIR DO MÊS DE REFERÊNCIA (granularidade mensal; o agente calcula por dia)").font = F_BOLD
    cabecalho(ws, b, 1, ["Horizonte", "Meses", "Comprometido", "Recebimentos previstos",
                         "Folga", "Saldo projetado no fim", "Menor saldo no período"])
    for i, (rot, n) in enumerate((("30 dias", 1), ("60 dias", 2), ("90 dias", 3), ("180 dias", 6))):
        r = b + 1 + i
        ws.cell(row=r, column=1, value=rot).font = F_BOLD
        ws.cell(row=r, column=2, value=n)
        per = f'$A${r1}:$A${r2},">="&MES_REF,$A${r1}:$A${r2},"<"&EDATE(MES_REF,B{r})'
        ws.cell(row=r, column=3, value=f"=SUMIFS($F${r1}:$F${r2},{per})")
        ws.cell(row=r, column=4, value=f"=SUMIFS($G${r1}:$G${r2},{per})")
        ws.cell(row=r, column=5, value=f"=D{r}-C{r}")
        ws.cell(row=r, column=6, value=f"=IFERROR(INDEX($I${r1}:$I${r2},MATCH(EDATE(MES_REF,B{r}-1),$A${r1}:$A${r2},0)),\"\")")
        ws.cell(row=r, column=7, value=f"=IFERROR(MINIFS($I${r1}:$I${r2},{per}),\"\")")
        for c in range(3, 8):
            ws.cell(row=r, column=c).number_format = C.BRL
    ws.freeze_panes = "B5"
    return r1, r2


def montar_previstos(wb):
    ws = wb[C.ABAS["prev"]]
    titulo(ws, "10 · Recebimentos previstos (contratado ≠ dinheiro disponível)",
           "Os registros ficam na aba 02. Aqui eles são agregados por mês e por atraso. "
           "Honorários futuros NÃO são dinheiro disponível para gastar.")
    hdr = ["Mês previsto", "Previsto (saldo)", "Parcial pendente", "Ponderado pela probabilidade",
           "Recebido no mês (efetivo)", "Recebido / (recebido + previsto)"]
    cabecalho(ws, 4, 1, hdr, [12, 15, 15, 18, 16, 16])
    r1, r2 = linhas_meses(ws)
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=" + sumifs("rec", "saldo", [("mesprev", A), ("sit", '"Previsto"')]))
        ws.cell(row=r, column=3, value="=" + sumifs("rec", "saldo", [("mesprev", A), ("sit", '"Recebido parcial"')]))
        ws.cell(row=r, column=4, value="=" + sumifs("rec", "pond", [("mesprev", A), ("sit", '"Previsto"')]) + "+"
                + sumifs("rec", "pond", [("mesprev", A), ("sit", '"Recebido parcial"')]))
        ws.cell(row=r, column=5, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("ext", '"S"')]))
        ws.cell(row=r, column=6, value=f'=IF(E{r}+B{r}+C{r}=0,"",E{r}/(E{r}+B{r}+C{r}))')
        for c in range(2, 6):
            ws.cell(row=r, column=c).number_format = C.BRL
        ws.cell(row=r, column=6).number_format = C.PCT
    col = 8
    cabecalho(ws, 4, col, ["Carteira a receber", "Valor (R$)"], [34, 16])
    itens = [
        ("Total a receber (todas as situações abertas)", "=SUM(" + rng("rec", "saldo") + ")"),
        ("Previsto (ainda no prazo)", "=" + sumifs("rec", "saldo", [("sit", '"Previsto"')])),
        ("Recebido parcial (saldo)", "=" + sumifs("rec", "saldo", [("sit", '"Recebido parcial"')])),
        ("Atrasado — até 30 dias", "=" + sumifs("rec", "saldo", [("sit", '"Atrasado"'), ("atraso", '"<=30"')])),
        ("Atrasado — 31 a 60 dias", "=" + sumifs("rec", "saldo", [("sit", '"Atrasado"'), ("atraso", '">30"'), ("atraso", '"<=60"')])),
        ("Atrasado — 61 a 90 dias", "=" + sumifs("rec", "saldo", [("sit", '"Atrasado"'), ("atraso", '">60"'), ("atraso", '"<=90"')])),
        ("Atrasado — mais de 90 dias", "=" + sumifs("rec", "saldo", [("sit", '"Atrasado"'), ("atraso", '">90"')])),
        ("Inadimplente", "=" + sumifs("rec", "saldo", [("sit", '"Inadimplente"')])),
        ("Ponderado pela probabilidade", "=SUM(" + rng("rec", "pond") + ")"),
    ]
    for i, (rot, f) in enumerate(itens):
        ws.cell(row=5 + i, column=col, value=rot)
        preencher(ws, 5 + i, col + 1, f)
    ws.freeze_panes = "B5"


def montar_investimentos(wb):
    ws = wb[C.ABAS["inv"]]
    titulo(ws, "12 · Dízimo — Regra 1 (18%) · Investimentos",
           "Destinado ≠ entregue: o dízimo conta como entregue quando houver lançamento na categoria Pessoal \"Dízimo (18%)\". Investimentos reais ficam na tabela abaixo.")
    hdr = ["Mês", "Total recebido (externo)", "Base de cálculo dos 18%", "Dízimo devido (18%)",
           "Dízimo entregue", "Acumulado devido", "Acumulado entregue",
           "Dízimo a entregar"]
    cabecalho(ws, 4, 1, hdr, [11, 15, 15, 15, 15, 15, 15, 17])
    r1, r2 = linhas_meses(ws)
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("ext", '"S"')]))
        ws.cell(row=r, column=3, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("b18", '"S"')]))
        ws.cell(row=r, column=4, value=f"=C{r}*PCT_INVEST")
        ws.cell(row=r, column=5, value="=" + sumifs("invmov", "valor", [("mes", A), ("tipo", '"Aporte"'), ("classe", '"Regra 18%"')]) + "+" + sumifs("pes", "valor", [("mes", A), ("cat", '"Dízimo (18%)"')]))
        ws.cell(row=r, column=6, value=f"=SUM(D${r1}:D{r})")
        ws.cell(row=r, column=7, value=f"=SUM(E${r1}:E{r})")
        ws.cell(row=r, column=8, value=f"=F{r}-G{r}")
        for c in range(2, 9):
            ws.cell(row=r, column=c).number_format = C.BRL
    col = 10
    cabecalho(ws, 4, col, ["Posição por finalidade", "Saldo (R$)"], [26, 15])
    for i, cl in enumerate(C.CLASSES_INVEST):
        ws.cell(row=5 + i, column=col, value=cl)
        extra = "+N(SALDO_RESERVA_INICIAL)" if cl == "Reserva de emergência" else ""
        preencher(ws, 5 + i, col + 1, "=" + sumifs("invmov", "efeito", [("classe", f'"{cl}"')]) + extra)
    ws.cell(row=5 + len(C.CLASSES_INVEST), column=col, value="Total investido").font = F_BOLD
    preencher(ws, 5 + len(C.CLASSES_INVEST), col + 1,
              f"=SUM({L(col + 1)}5:{L(col + 1)}{4 + len(C.CLASSES_INVEST)})").font = F_BOLD
    ws.cell(row=C.INVEST_LINHA_CAB - 1, column=1,
            value="MOVIMENTAÇÕES (aportes, resgates e rendimentos) — nada é aplicado ou resgatado sem autorização expressa da Carol").font = F_BOLD
    ws.freeze_panes = "B5"


def montar_premiacoes(wb):
    ws = wb[C.ABAS["prem"]]
    titulo(ws, "13 · Primícias — Regra 2 (total recebido ÷ 30)",
           "A referência é só um cálculo. Nada é pago nem lançado como despesa sem sua confirmação (colunas em branco).")
    hdr = ["Mês", "Base recebida (premiação)", "Divisor", "Referência de premiação",
           "Valor aprovado", "Data da aprovação", "Status", "Destino / beneficiário",
           "Contabilizado como despesa?", "Situação", "Observações"]
    cabecalho(ws, 4, 1, hdr, [11, 16, 8, 16, 14, 12, 12, 22, 12, 24, 30])
    r1, r2 = linhas_meses(ws)
    dv = DataValidation(type="list", formula1="L_STATUS_PREMIO", allow_blank=True)
    dv2 = DataValidation(type="list", formula1="L_SN", allow_blank=True)
    ws.add_data_validation(dv)
    ws.add_data_validation(dv2)
    dv.add(f"G{r1}:G{r2}")
    dv2.add(f"I{r1}:I{r2}")
    for r in range(r1, r2 + 1):
        ws.cell(row=r, column=2, value="=" + sumifs("rec", "vrec", [("mesrec", f"$A{r}"), ("bpre", '"S"')])).number_format = C.BRL
        ws.cell(row=r, column=3, value="=DIV_PREMIO")
        ws.cell(row=r, column=4, value=f"=IF(N(C{r})=0,0,B{r}/C{r})").number_format = C.BRL
        ws.cell(row=r, column=5).number_format = C.BRL
        ws.cell(row=r, column=6).number_format = C.DATA
        ws.cell(row=r, column=10, value=f'=IF(G{r}<>"",G{r},IF(D{r}>0,"Aguardando sua confirmação",""))')
    ws.freeze_panes = "B5"


def montar_ofertas(wb):
    ws = wb[C.ABAS["ofe"]]
    titulo(ws, "14 · Ofertas e contribuições",
           "Valores vêm da categoria 'Ofertas e contribuições' da aba 03.")
    hdr = ["Mês", "Total recebido (externo)", "Ofertas e contribuições", "% sobre o recebido",
           "Meta (%)", "Valor da meta", "Diferença (realizado − meta)"]
    cabecalho(ws, 4, 1, hdr, [11, 16, 16, 12, 10, 14, 16])
    r1, r2 = linhas_meses(ws)
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("ext", '"S"')])).number_format = C.BRL
        ws.cell(row=r, column=3, value="=" + sumifs("pes", "valor", [("mes", A), ("cat", '"Ofertas e contribuições"')] + EXCL)).number_format = C.BRL
        ws.cell(row=r, column=4, value=f'=IF(B{r}=0,"",C{r}/B{r})').number_format = C.PCT
        ws.cell(row=r, column=5, value='=IF(OFERTA_PCT="","",OFERTA_PCT)').number_format = C.PCT
        ws.cell(row=r, column=6, value=f'=IF(E{r}="","",B{r}*E{r})').number_format = C.BRL
        ws.cell(row=r, column=7, value=f'=IF(F{r}="","",C{r}-F{r})').number_format = C.BRL
    ws.freeze_panes = "B5"


def montar_anuncios(wb):
    ws = wb[C.ABAS["anu"]]
    titulo(ws, "15 · Anúncios e marketing do escritório",
           "Gastos vêm da aba 05. Leads, contratos e honorários contratados são preenchidos por você para medir retorno.")
    hdr = ["Mês"] + C.CAT_ESC_ANUNCIOS + ["Total marketing", "Recebimentos do escritório",
                                          "% dos recebimentos", "Leads", "Contratos fechados",
                                          "Honorários contratados (R$)", "Custo por lead",
                                          "Custo por contrato (CAC)", "Retorno (contratado ÷ gasto)"]
    cabecalho(ws, 4, 1, hdr, [11, 12, 12, 14, 12, 14, 15, 11, 9, 10, 15, 12, 13, 13])
    r1, r2 = linhas_meses(ws)
    n = len(C.CAT_ESC_ANUNCIOS)
    for r in range(r1, r2 + 1):
        A = f"$A{r}"
        for i, cat in enumerate(C.CAT_ESC_ANUNCIOS):
            ws.cell(row=r, column=2 + i, value="=" + sumifs("esc", "valor", [("mes", A), ("cat", f'"{cat}"')] + EXCL)).number_format = C.BRL
        tc = 2 + n
        ws.cell(row=r, column=tc, value=f"=SUM(B{r}:{L(tc - 1)}{r})").number_format = C.BRL
        ws.cell(row=r, column=tc + 1, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("centro", '"Escritório"'), ("ext", '"S"')])).number_format = C.BRL
        ws.cell(row=r, column=tc + 2, value=f'=IF({L(tc + 1)}{r}=0,"",{L(tc)}{r}/{L(tc + 1)}{r})').number_format = C.PCT
        ws.cell(row=r, column=tc + 5).number_format = C.BRL
        ws.cell(row=r, column=tc + 6, value=f'=IF(N({L(tc + 3)}{r})=0,"",{L(tc)}{r}/{L(tc + 3)}{r})').number_format = C.BRL
        ws.cell(row=r, column=tc + 7, value=f'=IF(N({L(tc + 4)}{r})=0,"",{L(tc)}{r}/{L(tc + 4)}{r})').number_format = C.BRL
        ws.cell(row=r, column=tc + 8, value=f'=IF(OR({L(tc)}{r}=0,N({L(tc + 5)}{r})=0),"",{L(tc + 5)}{r}/{L(tc)}{r})').number_format = "0.00\"x\""
    ws.freeze_panes = "B5"


def montar_giro(wb):
    ws = wb[C.ABAS["giro"]]
    titulo(ws, "16 · Capital de giro do escritório",
           "Faturamento ≠ lucro ≠ dinheiro disponível. Médias sobre os meses FECHADOS anteriores ao mês de referência.")
    hdr = ["Mês (fechado)", "Recebimentos do escritório", "Despesas operacionais",
           "dos quais: custos financeiros", "Pró-labore", "Resultado operacional",
           "Resultado após pró-labore"]
    cabecalho(ws, 4, 1, hdr, [13, 16, 16, 15, 13, 16, 16])
    ops = [("cat", '"<>Pró-labore"'), ("cat", '"<>Investimentos no escritório"')]
    for i in range(12):
        r = 5 + i
        ws.cell(row=r, column=1, value=f"=EDATE(MES_REF,-{i + 1})").number_format = "mmm/yyyy"
        A = f"$A{r}"
        ws.cell(row=r, column=2, value="=" + sumifs("rec", "vrec", [("mesrec", A), ("centro", '"Escritório"'), ("ext", '"S"')]))
        ws.cell(row=r, column=3, value="=" + sumifs("esc", "valor", [("mes", A)] + EXCL + ops))
        ws.cell(row=r, column=4, value="=" + sum3_tipos("valor", [("mes", A)], C.TIPOS_CUSTO_FINANCEIRO, tabs=("esc",)))
        ws.cell(row=r, column=5, value="=" + sumifs("esc", "valor", [("mes", A), ("cat", '"Pró-labore"')]))
        ws.cell(row=r, column=6, value=f"=B{r}-C{r}")
        ws.cell(row=r, column=7, value=f"=F{r}-E{r}")
        for c in range(2, 8):
            ws.cell(row=r, column=c).number_format = C.BRL
    J = 9
    cabecalho(ws, 4, J, ["Indicador", "Valor", "Como é calculado"], [40, 16, 60])
    win = "OFFSET($B$5,0,0,MESES_MEDIA,1)"
    wc = "OFFSET($C$5,0,0,MESES_MEDIA,1)"
    ind = [
        ("Média mensal de recebimentos", f"=AVERAGE({win})", C.BRL, "Média dos últimos MESES_MEDIA meses fechados."),
        ("Desvio padrão dos recebimentos", f"=IFERROR(STDEV({win}),0)", C.BRL, "Quanto a receita oscila."),
        ("Variação dos recebimentos (coef. de variação)", f"=IFERROR(J6/J5,\"\")", C.PCT, "Acima de 40% = receita muito instável."),
        ("Média mensal de despesas operacionais", f"=AVERAGE({wc})", C.BRL, "Exclui pró-labore e investimentos no escritório."),
        ("Honorários pendentes (no prazo + atrasados)", "=" + sumifs("rec", "saldo", [("centro", '"Escritório"'), ("sit", '"Previsto"')]) + "+" + sumifs("rec", "saldo", [("centro", '"Escritório"'), ("sit", '"Atrasado"')]) + "+" + sumifs("rec", "saldo", [("centro", '"Escritório"'), ("sit", '"Recebido parcial"')]), C.BRL, "Aba 02, centro Escritório."),
        ("Inadimplência (saldo inadimplente)", "=" + sumifs("rec", "saldo", [("centro", '"Escritório"'), ("sit", '"Inadimplente"')]), C.BRL, "Situação 'Inadimplente'."),
        ("Taxa de inadimplência", "=IFERROR(J10/SUMIFS(" + rng("rec", "vprev") + "," + rng("rec", "centro") + ",\"Escritório\"),\"\")", C.PCT, "Inadimplente ÷ total esperado do escritório."),
        ("Contas fixas mensais do escritório", "=SUMIFS(" + rng("fix", "vcentro") + "," + rng("fix", "centro") + ",\"Escritório\"," + rng("fix", "cat") + ",\"<>Pró-labore\")", C.BRL, "Aba 09, ativas."),
        ("Parcelas e dívidas futuras do escritório", "=SUMIFS(" + rng("par", "saldofut") + "," + rng("par", "centro") + ",\"Escritório\")+SUMIFS(" + rng("div", "saldo") + "," + rng("div", "centro") + ",\"Escritório\")", C.BRL, "Abas 07 e 08."),
        ("Caixa atual do escritório", "=N(SALDO_CAIXA_PJ)", C.BRL, "Parâmetro SALDO_CAIXA_PJ (aba 19)."),
        ("Recebimento conservador (média − 1 desvio)", "=MAX(0,J5-J6)", C.BRL, "Base prudente para retiradas."),
        ("Retirada máxima sustentável (pró-labore)", "=MAX(0,J15-J8-J19)", C.BRL, "Conservador − despesas operacionais − reforço de caixa."),
    ]
    for i, (rot, f, fmt, nota) in enumerate(ind):
        r = 5 + i
        ws.cell(row=r, column=J, value=rot)
        preencher(ws, r, J + 1, f, fmt)
        ws.cell(row=r, column=J + 2, value=nota).font = F_SUB
    # Cenários
    b = 19
    cabecalho(ws, b - 1, J, ["Cenário de reserva empresarial", "Meta (R$)", "Falta (R$) / reforço mensal em 12 meses"], None)
    for i, n in enumerate((3, 4, 6)):
        r = b + i + 1
        ws.cell(row=r, column=J, value=f"{n} meses de despesas operacionais")
        preencher(ws, r, J + 1, f"=J8*{n}")
        preencher(ws, r, J + 2, f"=MAX(0,J{r}-J14)")
    # J19 = reforço mensal p/ cenário escolhido (META_GIRO_MESES) — ou 3 meses se vazio
    ws.cell(row=b, column=J, value="Reforço mensal de caixa sugerido (meta ÷ 12)")
    preencher(ws, b, J + 1, "=MAX(0,J8*IF(N(META_GIRO_MESES)=0,3,META_GIRO_MESES)-J14)/12")
    ws.cell(row=b, column=J + 2, value="Usa META_GIRO_MESES (ou 3 meses se não definido).").font = F_SUB
    ws.freeze_panes = "A5"


def montar_planejamento(wb):
    ws = wb[C.ABAS["plan"]]
    titulo(ws, "17 · Planejamento mensal e orçamento 2027",
           "A distribuição será proposta APÓS o diagnóstico de dez/2026. Percentuais em branco = ainda não definidos (nada inventado).")
    cabecalho(ws, 4, 1, ["Destino dos recebimentos", "% proposto", "Valor sobre a média mensal de recebimentos do escritório",
                         "Critério / observação"], [34, 11, 18, 70])
    destinos = [
        ("Dízimo — Igreja (Regra 1)", "=PCT_INVEST", "Sua regra: 18% dos recebimentos efetivos."),
        ("Primícias — Igreja (Regra 2)", "=1/DIV_PREMIO", "Total recebido ÷ 30."),
        ("Reserva de emergência", None, "Até atingir META_RESERVA_MESES de custo pessoal."),
        ("Capital de giro do escritório", None, "Ver aba 16 (cenários 3/4/6 meses)."),
        ("Pró-labore", None, "Limitado à 'retirada máxima sustentável' (aba 16)."),
        ("Despesas pessoais", None, "Teto definido pelo orçamento abaixo."),
        ("Despesas do filho", None, "Custo mensal real medido na aba 04."),
        ("Despesas familiares", None, "Inclui apoio à mãe/família."),
        ("Quitação de dívidas", None, "Prioridade pela taxa (aba 08)."),
        ("Impostos e obrigações", None, "Provisão sobre o faturamento."),
        ("Premiações (Regra 2)", None, "Referência = recebido ÷ 30; depende da sua confirmação."),
    ]
    for i, (d, pct, obs) in enumerate(destinos):
        r = 5 + i
        ws.cell(row=r, column=1, value=d)
        c = ws.cell(row=r, column=2, value=pct)
        c.number_format = C.PCT
        c.fill = PatternFill("solid", fgColor="FEF9C3")
        preencher(ws, r, 3, f'=IF(B{r}="","",B{r}*{q(C.ABAS["giro"])}!J5)')
        ws.cell(row=r, column=4, value=obs).font = F_SUB
    r = 15
    ws.cell(row=r, column=1, value="Soma dos percentuais").font = F_BOLD
    ws.cell(row=r, column=2, value="=SUM(B5:B14)").number_format = C.PCT
    ws.cell(row=r, column=4, value='=IF(SUM(B5:B14)>1,"⚠ A soma passa de 100%","")')

    b = 18
    meses27 = [dt.date(2027, m, 1) for m in range(1, 13)]
    hdr = ["Centro", "Categoria", "Orçado mensal"] + [m for m in meses27] + ["Total 2027", "Média mensal", "Média ÷ orçado"]
    cabecalho(ws, b, 1, [h if not isinstance(h, dt.date) else None for h in hdr],
              [12, 30, 13] + [11] * 12 + [13, 12, 10])
    for j, m in enumerate(meses27):
        c = ws.cell(row=b, column=4 + j, value=m)
        c.number_format = "mmm/yy"
    r = b + 1
    for centro in C.CENTROS:
        tk = C.ABA_CENTRO[centro]
        for cat in C.CATEGORIAS[centro]:
            ws.cell(row=r, column=1, value=centro)
            ws.cell(row=r, column=2, value=cat)
            ws.cell(row=r, column=3).number_format = C.BRL
            ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor="FEF9C3")
            for j in range(12):
                col = 4 + j
                ws.cell(row=r, column=col, value="=" + sumifs(tk, "valor", [("mes", f"{L(col)}${b}"), ("cat", f"$B{r}")] + EXCL)).number_format = C.BRL
            ws.cell(row=r, column=16, value=f"=SUM(D{r}:O{r})").number_format = C.BRL
            ws.cell(row=r, column=17, value=f"=IFERROR(AVERAGEIF(D{r}:O{r},\"<>0\"),0)").number_format = C.BRL
            ws.cell(row=r, column=18, value=f'=IF(N(C{r})=0,"",Q{r}/C{r})').number_format = C.PCT
            r += 1
    ws.conditional_formatting.add(f"R{b + 1}:R{r}", CellIsRule(operator="greaterThan", formula=["1"],
                                                             fill=PatternFill("solid", fgColor=COR["vermelho"])))
    ws.auto_filter.ref = f"A{b}:R{r - 1}"
    ws.freeze_panes = f"D{b + 1}"


def montar_cartoes(wb):
    ws = wb[C.ABAS["car"]]
    titulo(ws, "06 · Cartões de crédito",
           "Cadastro (linhas 5–16) e resumo de faturas (a partir da linha 21). "
           "Os lançamentos de cada fatura ficam nas abas 03/04/05 com 'Conta / cartão' e 'Mês da fatura'.")
    montar_tabela(wb, "car")
    ws.cell(row=C.FATURA_LINHA_CAB - 1, column=1,
            value="FATURAS — composição calculada a partir dos lançamentos; 'Diferença conferência' ≠ 0 indica lançamento faltando ou sobrando").font = F_BOLD
    montar_tabela(wb, "fat")
    let = letras(C.COLS_CARTAO)
    cab, cap = C.LINHA_CAB, C.CARTAO_LINHAS
    nome_def(wb, "T_CARTOES", f"{q(ws.title)}!$A${cab + 1}:${L(len(C.COLS_CARTAO))}${cab + cap}")
    nome_def(wb, "H_CARTOES", f"{q(ws.title)}!$A${cab}:${L(len(C.COLS_CARTAO))}${cab}")
    nome_def(wb, "L_CARTOES", f"{q(ws.title)}!$A${cab + 1}:$A${cab + cap}")
    ws.freeze_panes = None


def montar_dashboard(wb):
    ws = wb[C.ABAS["dash"]]
    titulo(ws, "CENTRAL FINANCEIRA 2027 — Carol", "Diagnóstico: dez/2026 · Execução: jan–dez/2027. "
           "Escolha o mês e a visão (consolidado ou centro de custo).", COR["marca"])
    for col, w in zip("ABCDEFGHIJ", (34, 18, 4, 34, 18, 4, 34, 18, 4, 18)):
        ws.column_dimensions[col].width = w
    ws["A4"], ws["A5"] = "Mês de análise", "Visão"
    ws["B4"] = "=MES_REF"
    ws["B4"].number_format = "mmm/yyyy"
    ws["B5"] = "Consolidado"
    for c in ("B4", "B5"):
        ws[c].fill = PatternFill("solid", fgColor="FEF9C3")
        ws[c].font = Font(bold=True, size=12)
    dv = DataValidation(type="list", formula1="L_VISAO", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B5")
    dvm = DataValidation(type="list", formula1=f"{q(C.ABAS['fluxo'])}!$A$5:$A${4 + C.N_MESES}")
    ws.add_data_validation(dvm)
    dvm.add("B4")
    ws["D4"] = "Data de referência"
    ws["E4"] = "=DATA_REF"
    ws["E4"].number_format = C.DATA

    # Tabela auxiliar por centro (linhas 40+)
    h = 40
    ws.cell(row=h - 1, column=1, value="Quadro auxiliar por centro de custo (mês de análise)").font = F_BOLD
    cabecalho(ws, h, 1, ["Centro", "Gasto no mês (competência)", "Custos financeiros no mês",
                         "Pendente de pagamento", "Contas fixas mensais", "Receitas recebidas no mês"])
    M = "$B$4"
    linhas = []
    for i, centro in enumerate(C.CENTROS):
        r = h + 1 + i
        tk = C.ABA_CENTRO[centro]
        ws.cell(row=r, column=1, value=centro)
        preencher(ws, r, 2, "=" + sumifs(tk, "valor", [("mes", M)] + EXCL))
        preencher(ws, r, 3, "=" + sum3_tipos("valor", [("mes", M)], C.TIPOS_CUSTO_FINANCEIRO, tabs=(tk,)))
        preencher(ws, r, 4, "=" + sumifs(tk, "valor", [("status", '"Pendente"')] + EXCL))
        preencher(ws, r, 5, "=SUMIFS(" + rng("fix", "vcentro") + "," + rng("fix", "centro") + f',"{centro}")')
        rec = "0" if centro == "Filho" else sumifs("rec", "vrec", [("mesrec", M), ("centro", f'"{centro}"')])
        preencher(ws, r, 6, "=" + rec)
        linhas.append(r)
    rc = h + 4
    ws.cell(row=rc, column=1, value="Consolidado").font = F_BOLD
    prol = sumifs("esc", "valor", [("mes", M), ("cat", '"Pró-labore"')])
    preencher(ws, rc, 2, f"=SUM(B{h + 1}:B{h + 3})-{prol}")
    for col in (3, 4, 5):
        preencher(ws, rc, col, f"=SUM({L(col)}{h + 1}:{L(col)}{h + 3})")
    preencher(ws, rc, 6, "=" + sumifs("rec", "vrec", [("mesrec", M), ("ext", '"S"')]))
    aux = f"$A${h + 1}:$F${rc}"

    def v(colidx):
        return f'VLOOKUP($B$5,{aux},{colidx},0)'

    fl = q(C.ABAS["fluxo"])
    fluxo_mes = lambda col: f"IFERROR(INDEX({fl}!${col}$5:${col}${4 + C.N_MESES},MATCH($B$4,{fl}!$A$5:$A${4 + C.N_MESES},0)),0)"
    inv = q(C.ABAS["inv"])
    inv_mes = lambda col: f"IFERROR(INDEX({inv}!${col}$5:${col}${4 + C.N_MESES},MATCH($B$4,{inv}!$A$5:$A${4 + C.N_MESES},0)),0)"
    pre = q(C.ABAS["prem"])
    giro = q(C.ABAS["giro"])

    blocos = [
        (7, 1, "VISÃO GERAL DO MÊS", [
            ("Receitas recebidas", "=" + v(6)),
            ("Despesas (competência)", "=" + v(2)),
            ("Saldo do mês", "=B9-B10"),
            ("Juros, IOF, multas e tarifas", "=" + v(3)),
            ("Contas fixas mensais", "=" + v(5)),
            ("Pendente de pagamento (todos os meses)", "=" + v(4)),
        ]),
        (7, 4, "CAIXA E RECEBÍVEIS (consolidado)", [
            ("Saldo projetado no fim do mês", "=" + fluxo_mes("M")),
            ("A receber — previsto no prazo", "=SUMIFS(" + rng("rec", "saldo") + "," + rng("rec", "sit") + ',"Previsto")'),
            ("A receber — atrasado", "=SUMIFS(" + rng("rec", "saldo") + "," + rng("rec", "sit") + ',"Atrasado")'),
            ("Inadimplente", "=SUMIFS(" + rng("rec", "saldo") + "," + rng("rec", "sit") + ',"Inadimplente")'),
            ("Comprometido no mês (fluxo)", "=" + fluxo_mes("J")),
            ("Falta para fechar o mês", "=MAX(0," + fluxo_mes("J") + "+" + fluxo_mes("K") + "-" + fluxo_mes("C") + "-" + fluxo_mes("D") + "-" + fluxo_mes("B") + ")"),
        ]),
        (7, 7, "CARTÕES E DÍVIDAS", [
            ("Faturas lançadas e não pagas", "=SUM(" + rng("car", "aberto") + ")"),
            ("Parcelas futuras de cartão/carnês", "=SUM(" + rng("par", "saldofut") + ")"),
            ("Saldo de dívidas e refinanciamentos", "=SUM(" + rng("div", "saldo") + ")"),
            ("ENDIVIDAMENTO TOTAL", "=H9+H10+H11"),
            ("Juros estimados por mês (dívidas ativas)", "=SUM(" + rng("div", "jmes") + ")"),
            ("Custo financeiro pago no mês (todas)", "=" + sum3_tipos("valor", [("mes", M)], C.TIPOS_CUSTO_FINANCEIRO)),
        ]),
        (17, 1, "DÍZIMO (Regra 1 — 18%)", [
            ("Base de cálculo no mês", "=" + inv_mes("C")),
            ("Dízimo devido no mês (18%)", "=" + inv_mes("D")),
            ("Dízimo entregue no mês", "=" + inv_mes("E")),
            ("Acumulado destinado", "=" + inv_mes("F")),
            ("Acumulado investido", "=" + inv_mes("G")),
            ("Ainda disponível para investir", "=" + inv_mes("H")),
        ]),
        (17, 4, "PREMIAÇÃO E RESERVAS", [
            ("Referência de premiação (÷30)", f"=IFERROR(INDEX({pre}!$D$5:$D${4 + C.N_MESES},MATCH($B$4,{pre}!$A$5:$A${4 + C.N_MESES},0)),0)"),
            ("Situação da premiação", f"=IFERROR(INDEX({pre}!$J$5:$J${4 + C.N_MESES},MATCH($B$4,{pre}!$A$5:$A${4 + C.N_MESES},0)),\"\")"),
            ("Reserva de emergência acumulada", f"=SUMIFS({inv}!$K$5:$K$9,{inv}!$J$5:$J$9,\"Reserva de emergência\")"),
            ("Total investido (todas as finalidades)", f"={inv}!K{5 + len(C.CLASSES_INVEST)}"),
            ("Caixa do escritório (informado)", "=N(SALDO_CAIXA_PJ)"),
            ("Meta capital de giro (3 meses)", f"={giro}!J20"),
        ]),
        (17, 7, "ESCRITÓRIO", [
            ("Média de recebimentos (meses fechados)", f"={giro}!J5"),
            ("Variação da receita (CV)", f"={giro}!J7"),
            ("Média de despesas operacionais", f"={giro}!J8"),
            ("Retirada máxima sustentável", f"={giro}!J16"),
            ("Anúncios no mês", "=" + "+".join(sumifs("esc", "valor", [("mes", M), ("cat", f'"{c}"')] + EXCL) for c in C.CAT_ESC_ANUNCIOS)),
            ("Softwares e assinaturas no mês", "=" + "+".join(sumifs("esc", "valor", [("mes", M), ("cat", f'"{c}"')] + EXCL) for c in C.CAT_ESC_SOFTWARE)),
        ]),
    ]
    for (r0, c0, tit, itens) in blocos:
        t = ws.cell(row=r0, column=c0, value=tit)
        t.font = Font(bold=True, color="FFFFFF")
        t.fill = PatternFill("solid", fgColor=COR["marca"])
        ws.cell(row=r0, column=c0 + 1).fill = PatternFill("solid", fgColor=COR["marca"])
        for i, (rot, f) in enumerate(itens):
            r = r0 + 1 + i + (1 if r0 == 7 else 0)
            a = ws.cell(row=r, column=c0, value=rot)
            a.fill = FILL_KPI
            a.border = BORDA
            b = ws.cell(row=r, column=c0 + 1, value=f)
            b.number_format = C.PCT if "CV" in rot else C.BRL
            b.font = Font(bold=True, size=11)
            b.fill = FILL_KPI
            b.border = BORDA
    ws.conditional_formatting.add("B11", CellIsRule(operator="lessThan", formula=["0"], font=Font(bold=True, color="DC2626")))
    ws.conditional_formatting.add("E9", CellIsRule(operator="lessThan", formula=["0"], font=Font(bold=True, color="DC2626")))
    ws["A26"] = "Gráficos (abaixo): entradas × saídas por mês · saldo projetado · compromissos futuros · gasto por centro."
    ws["A26"].font = F_SUB
    ws.freeze_panes = "A6"


def adicionar_graficos(wb):
    """Gráficos do dashboard. Chamado ao gerar e após cada gravação, pois o
    openpyxl não preserva gráficos ao reabrir o arquivo."""
    ws = wb[C.ABAS["dash"]]
    ws._charts = []
    fl = wb[C.ABAS["fluxo"]]
    pj = wb[C.ABAS["proj"]]
    n = C.N_MESES
    cats = Reference(fl, min_col=1, min_row=5, max_row=4 + n)

    g1 = BarChart()
    g1.title = "Entradas × saídas por mês"
    g1.y_axis.title = "R$"
    g1.add_data(Reference(fl, min_col=3, min_row=4, max_row=4 + n), titles_from_data=True)
    g1.add_data(Reference(fl, min_col=10, min_row=4, max_row=4 + n), titles_from_data=True)
    g1.set_categories(cats)
    g1.height, g1.width = 8, 17
    ws.add_chart(g1, "A28")

    g2 = LineChart()
    g2.title = "Saldo final projetado"
    g2.add_data(Reference(fl, min_col=13, min_row=4, max_row=4 + n), titles_from_data=True)
    g2.set_categories(cats)
    g2.height, g2.width = 8, 17
    ws.add_chart(g2, "E28")

    g3 = BarChart()
    g3.type = "col"
    g3.grouping = "stacked"
    g3.overlap = 100
    g3.title = "Calendário de compromissos"
    for col in (2, 3, 4, 5):
        g3.add_data(Reference(pj, min_col=col, min_row=4, max_row=4 + n), titles_from_data=True)
    g3.set_categories(Reference(pj, min_col=1, min_row=5, max_row=4 + n))
    g3.height, g3.width = 8, 17
    ws.add_chart(g3, "A46")

    g4 = BarChart()
    g4.type = "bar"
    g4.title = "Gasto do mês por centro"
    g4.add_data(Reference(ws, min_col=2, min_row=40, max_row=43), titles_from_data=True)
    g4.set_categories(Reference(ws, min_col=1, min_row=41, max_row=43))
    g4.height, g4.width = 8, 17
    ws.add_chart(g4, "E46")


def gerar(destino: Path = C.MODELO) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    for k, nome in C.ABAS.items():
        ws = wb.create_sheet(nome)
        if k in ("pes", "fil", "esc"):
            ws.sheet_properties.tabColor = CENTRO_COR[k]
        elif k == "dash":
            ws.sheet_properties.tabColor = COR["marca"]
    montar_categorias(wb)
    tit = {
        "rec": ("02 · Receitas", "Uma linha por recebimento (previsto ou realizado). Valor contratado ≠ valor recebido. "
                "Tipos internos (distribuição do escritório, transferências entre contas próprias) não somam no consolidado."),
        "pes": ("03 · Despesas pessoais", "Despesa mista? Lance o valor total e o % deste centro; repita no outro centro com o % restante e o mesmo 'ID grupo'."),
        "fil": ("04 · Despesas do filho", "Custo real de manutenção do seu filho."),
        "esc": ("05 · Despesas do escritório", "Pró-labore é despesa do escritório, mas é transferência interna no consolidado."),
        "par": ("07 · Parcelamentos", "Compras parceladas (cartão/carnê). As parcelas futuras alimentam o calendário de compromissos."),
        "div": ("08 · Dívidas e refinanciamentos", "Ao refinanciar: marque a dívida antiga como 'Refinanciada' (sai do saldo) e cadastre a nova com 'Substitui (ID anterior)'. Nunca apague."),
        "fix": ("09 · Contas fixas", "Recorrentes. Ao lançar o pagamento, preencha 'ID vínculo' com o ID da conta fixa para não contar duas vezes."),
        "imp": ("20 · Histórico de importações e sincronizações", "Cada arquivo importado ou sincronização com o app gera uma linha."),
        "log": ("21 · Log de alterações", "Toda alteração feita pelo agente em registros existentes fica registrada aqui."),
    }
    cat_lista = {"pes": "L_CAT_PESSOAL", "fil": "L_CAT_FILHO", "esc": "L_CAT_ESCRITORIO"}
    for tk, (t, s) in tit.items():
        ws = wb[info(tk)[0]]
        titulo(ws, t, s)
        montar_tabela(wb, tk, cat_lista.get(tk))
    montar_cartoes(wb)
    ws = wb[C.ABAS["inv"]]
    montar_investimentos(wb)
    montar_tabela(wb, "invmov")
    montar_previstos(wb)
    montar_fluxo(wb)
    montar_projecao(wb)
    montar_premiacoes(wb)
    montar_ofertas(wb)
    montar_anuncios(wb)
    montar_giro(wb)
    montar_planejamento(wb)
    montar_dashboard(wb)
    adicionar_graficos(wb)
    wb.active = 0
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


# ---------------------------------------------------------------------------
# Leitura e gravação de dados
# ---------------------------------------------------------------------------
CHAVE_PRESENCA = {"car": "nome", "log": "quando", "imp": "id"}


def abrir(path: Path = C.PLANILHA):
    if not path.exists():
        if not C.MODELO.exists():
            gerar(C.MODELO)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(C.MODELO, path)
    return load_workbook(path)


def ler_tabela(wb, tkey) -> list[dict]:
    nome, cols, cab, cap = info(tkey)
    ws = wb[nome]
    out = []
    pres = CHAVE_PRESENCA.get(tkey, "id")
    idx = {c[0]: i + 1 for i, c in enumerate(cols)}
    for r in range(cab + 1, ws.max_row + 1):
        if r > cab + cap and ws.cell(row=r, column=idx[pres]).value in (None, ""):
            break
        reg = {}
        vazio = True
        for k, _h, _w, tipo, _e in cols:
            if tipo != "in":
                continue
            v = ws.cell(row=r, column=idx[k]).value
            if isinstance(v, dt.datetime):
                v = v.date()
            reg[k] = v
            if v not in (None, ""):
                vazio = False
        if vazio:
            continue
        reg["_row"] = r
        out.append(reg)
    return out


def proxima_linha(wb, tkey) -> int:
    nome, cols, cab, cap = info(tkey)
    ws = wb[nome]
    idx = {c[0]: i + 1 for i, c in enumerate(cols)}
    pres = idx[CHAVE_PRESENCA.get(tkey, "id")]
    r = cab + 1
    while ws.cell(row=r, column=pres).value not in (None, ""):
        r += 1
    return r


def inserir(wb, tkey, reg: dict) -> int:
    nome, cols, cab, cap = info(tkey)
    ws = wb[nome]
    r = proxima_linha(wb, tkey)
    if tkey == "car" and r > cab + cap:
        raise RuntimeError("Limite de 12 cartões no cadastro atingido.")
    if r > cab + cap:  # além da área pré-formatada: replica fórmulas/formatos
        escrever_linha_formulas(ws, tkey, r)
    for i, (k, _h, _w, tipo, _e) in enumerate(cols):
        if tipo == "in" and k in reg and reg[k] is not None:
            ws.cell(row=r, column=i + 1, value=reg[k])
    return r


def atualizar(wb, tkey, row: int, patch: dict, motivo: str, autor="agente", idimp=None):
    nome, cols, cab, cap = info(tkey)
    ws = wb[nome]
    idx = {c[0]: i + 1 for i, c in enumerate(cols)}
    reg_id = ws.cell(row=row, column=idx.get("id", idx.get("nome", 1))).value
    for k, novo in patch.items():
        cell = ws.cell(row=row, column=idx[k])
        antigo = cell.value
        if antigo == novo:
            continue
        cell.value = novo
        registrar_log(wb, autor, nome, reg_id, "Alteração", k, antigo, novo, motivo, idimp)


def registrar_log(wb, autor, aba, registro, acao, campo, antes, depois, motivo, idimp=None):
    inserir(wb, "log", {
        "quando": dt.datetime.now().replace(microsecond=0), "autor": autor, "aba": aba,
        "registro": str(registro) if registro is not None else None, "acao": acao,
        "campo": campo, "antes": None if antes is None else str(antes),
        "depois": None if depois is None else str(depois), "motivo": motivo, "idimp": idimp,
    })


def salvar(wb, path: Path = C.PLANILHA):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        bk = path.parent / "backups"
        bk.mkdir(exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy(path, bk / f"{path.stem}-{stamp}.xlsx")
    adicionar_graficos(wb)
    wb.save(path)
    return path
