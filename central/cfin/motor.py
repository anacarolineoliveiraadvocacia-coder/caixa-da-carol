"""Motor de cálculo financeiro.

Lê os DADOS DE ENTRADA da planilha e recalcula tudo em Python (não depende
de valores em cache do Excel). Espelha as fórmulas das abas 10, 11, 12, 13,
16 e 18 e acrescenta o que uma planilha não faz bem: projeção diária,
avaliação de compras (VERDE/AMARELO/VERMELHO), priorização de dívidas e o
relatório de fechamento mensal.
"""
from __future__ import annotations

import calendar
import datetime as dt
import statistics
from dataclasses import dataclass, field

from . import config as C
from . import planilha as P


def mes_de(d):
    return dt.date(d.year, d.month, 1) if d else None


def add_meses(m: dt.date, n: int) -> dt.date:
    y, mm = divmod(m.month - 1 + n, 12)
    return dt.date(m.year + y, mm + 1, 1)


def num(v) -> float:
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def brl(v: float) -> str:
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-R$ " if v < 0 else "R$ ") + s


def dia_no_mes(m: dt.date, dia) -> dt.date:
    d = int(num(dia) or 10)
    return dt.date(m.year, m.month, min(max(d, 1), calendar.monthrange(m.year, m.month)[1]))


@dataclass
class Dados:
    params: dict
    tipos_rec: dict
    prob: dict
    receitas: list = field(default_factory=list)
    despesas: list = field(default_factory=list)
    cartoes: list = field(default_factory=list)
    faturas: list = field(default_factory=list)
    parcel: list = field(default_factory=list)
    dividas: list = field(default_factory=list)
    fixas: list = field(default_factory=list)
    invest: list = field(default_factory=list)
    premios: list = field(default_factory=list)

    @property
    def ref(self) -> dt.date:
        return self.params["DATA_REF"]

    @property
    def mes_ref(self) -> dt.date:
        return mes_de(self.ref)


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------
def _valor_nome(wb, nome):
    dn = wb.defined_names.get(nome)
    if dn is None:
        return None
    for aba, ref in dn.destinations:
        ws = wb[aba]
        ref = ref.replace("$", "")
        if ":" in ref:
            return [[c.value for c in row] for row in ws[ref]]
        return ws[ref].value


def carregar(wb, data_ref: dt.date | None = None) -> Dados:
    params = {}
    for nome, *_ in C.PARAMETROS:
        v = _valor_nome(wb, nome)
        if isinstance(v, str) and v.startswith("="):
            v = None
        if isinstance(v, dt.datetime):
            v = v.date()
        params[nome] = v
    params["DATA_REF"] = data_ref or params.get("DATA_REF") or dt.date.today()
    if isinstance(params["DATA_REF"], dt.datetime):
        params["DATA_REF"] = params["DATA_REF"].date()
    tipos = {r[0]: {"centro": r[1], "b18": r[2], "bpre": r[3], "ext": r[4]}
             for r in (_valor_nome(wb, "T_TIPO_REC") or []) if r[0]}
    prob = {r[0]: num(r[1]) for r in (_valor_nome(wb, "T_PROB") or []) if r[0]}
    d = Dados(params=params, tipos_rec=tipos, prob=prob)

    ref = d.ref
    for r in P.ler_tabela(wb, "rec"):
        vprev = num(r["vcontr"]) - num(r["desc"]) if r["vcontr"] not in (None, "") else 0.0
        vrec = num(r["vrec"])
        if vprev == 0 and vrec == 0:
            sit = ""
        elif r["sitinf"] == "Cancelado":
            sit = "Cancelado"
        elif r["sitinf"] == "Inadimplente":
            sit = "Inadimplente"
        elif vrec > 0:
            sit = "Recebido parcial" if vrec < vprev - 0.005 else "Recebido"
        elif r["dprev"] and r["dprev"] < ref:
            sit = "Atrasado"
        else:
            sit = "Previsto"
        saldo = 0.0 if sit in ("", "Cancelado", "Recebido") else max(0.0, vprev - vrec)
        t = tipos.get(r["tipo"], {})
        r.update(vprev=vprev, vrec_n=vrec, sit=sit, saldo=saldo,
                 mesrec=mes_de(r["drec"]), mesprev=mes_de(r["dprev"]),
                 pond=saldo * prob.get(r["prob"] or "Média", 0.6),
                 b18=t.get("b18", "N"), bpre=t.get("bpre", "N"), ext=t.get("ext", "S"),
                 atraso=(ref - r["dprev"]).days if sit in ("Atrasado", "Inadimplente") and r["dprev"] else None)
        d.receitas.append(r)

    for centro in C.CENTROS:
        for r in P.ler_tabela(wb, C.ABA_CENTRO[centro]):
            rateio = r["rateio"] if r["rateio"] not in (None, "") else 1
            mes = mes_de(r["data"])
            r.update(centro=centro, valor=num(r["vtotal"]) * num(rateio), mes=mes,
                     mescx=mes_de(r["venc"]) if r["venc"] else mes)
            d.despesas.append(r)

    d.cartoes = P.ler_tabela(wb, "car")
    ult = {c["nome"]: mes_de(c["ultfat"]) if c["ultfat"] else None for c in d.cartoes}
    d.faturas = P.ler_tabela(wb, "fat")
    for r in P.ler_tabela(wb, "par"):
        n = int(num(r["n"]))
        vparc = num(r["vparc_in"]) or (num(r["vtotal"]) / n if n else 0.0)
        mes1 = mes_de(r["mes1"])
        mesult = add_meses(mes1, n - 1) if mes1 and n else None
        ate = 0
        if mes1:
            ate = max(0, min(n, (d.mes_ref.year - mes1.year) * 12 + d.mes_ref.month - mes1.month + 1))
        rest = n - ate if mes1 else 0
        r.update(vparc=vparc, mes1=mes1, mesult=mesult, ate=ate, rest=rest,
                 saldofut=rest * vparc if r["status"] == "Ativo" else 0.0,
                 custo=vparc * n, excl=ult.get(r["credor"]))
        d.parcel.append(r)
    for r in P.ler_tabela(wb, "div"):
        n = int(num(r["n"]))
        mes1 = mes_de(r["mes1"])
        rest = n - int(num(r["pagas"])) if n else 0
        ativa = r["status"] == "Ativa"
        saldo = (num(r["sdinf"]) or rest * num(r["vparc"])) if ativa else 0.0
        taxa = num(r["taxa"])
        r.update(mes1=mes1, mesult=add_meses(mes1, n - 1) if mes1 and n else None, rest=rest,
                 saldo=saldo, taxa=taxa, jmes=saldo * taxa if ativa else 0.0,
                 custo=num(r["vparc"]) * n,
                 excl=ult.get(r["viacartao"]) if r["viacartao"] else None)
        d.dividas.append(r)
    for r in P.ler_tabela(wb, "fix"):
        rateio = r["rateio"] if r["rateio"] not in (None, "") else 1
        r.update(vcentro=num(r["valor"]) * num(rateio) if r["ativa"] == "S" else 0.0,
                 ini=mes_de(r["ini"]), fim=mes_de(r["fim"]))
        d.fixas.append(r)
    for r in P.ler_tabela(wb, "invmov"):
        r.update(mes=mes_de(r["data"]), valor=num(r["valor"]),
                 efeito=-num(r["valor"]) if r["tipo"] == "Resgate" else num(r["valor"]))
        d.invest.append(r)
    return d


# ---------------------------------------------------------------------------
# Somatórios básicos (mesma lógica das fórmulas)
# ---------------------------------------------------------------------------
def gasto(d: Dados, *, mes=None, mescx=None, centro=None, status=None, forma=None,
          cats=None, tipos=None, sem_prolabore=False, cat_excl=()):
    tot = 0.0
    for r in d.despesas:
        if r["tipo"] in C.TIPOS_EXCLUIDOS:
            continue
        if centro and r["centro"] != centro:
            continue
        if mes and r["mes"] != mes:
            continue
        if mescx and r["mescx"] != mescx:
            continue
        if status and r["status"] != status:
            continue
        if forma and r["forma"] != forma:
            continue
        if cats and r["cat"] not in cats:
            continue
        if tipos and r["tipo"] not in tipos:
            continue
        if sem_prolabore and r["centro"] == "Escritório" and r["cat"] == "Pró-labore":
            continue
        if r["centro"] == "Escritório" and r["cat"] in cat_excl:
            continue
        tot += r["valor"]
    return tot


def recebido(d: Dados, mes=None, centro=None, so_externa=False, base=None):
    tot = 0.0
    for r in d.receitas:
        if mes and r["mesrec"] != mes:
            continue
        if centro and r["centro"] != centro:
            continue
        if so_externa and r["ext"] != "S":
            continue
        if base and r[base] != "S":
            continue
        tot += r["vrec_n"]
    return tot


def _lancado(d: Dados, vinc_id, mes) -> bool:
    if vinc_id in (None, ""):
        return False
    return any(r["vinc"] == vinc_id and r["mescx"] == mes for r in d.despesas)


def fixas_a_lancar(d: Dados, m):
    return sum(f["vcentro"] for f in d.fixas
               if f["ativa"] == "S" and (not f["ini"] or f["ini"] <= m)
               and (not f["fim"] or f["fim"] >= m) and f["cat"] != "Pró-labore"
               and not _lancado(d, f["id"], m))


def parcelas_a_vencer(d: Dados, m, itens=False):
    out = []
    for p in d.parcel:
        if p["status"] == "Ativo" and p["mes1"] and p["mes1"] <= m <= p["mesult"] \
                and (not p["excl"] or p["excl"] < m) and not _lancado(d, p["id"], m):
            out.append(p)
    return out if itens else sum(p["vparc"] for p in out)


def dividas_a_vencer(d: Dados, m, itens=False):
    out = []
    for v in d.dividas:
        if v["status"] == "Ativa" and v["mes1"] and v["mes1"] <= m <= v["mesult"] \
                and (not v["excl"] or v["excl"] < m) and not _lancado(d, v["id"], m):
            out.append(v)
    return out if itens else sum(num(v["vparc"]) for v in out)


def fluxo(d: Dados, meses=None):
    meses = meses or C.meses_quadro()
    saldo = num(d.params.get("SALDO_INICIAL"))
    out = []
    for m in meses:
        futuro = m >= d.mes_ref
        e_rec = recebido(d, mes=m, so_externa=True)
        e_prev = sum(r["saldo"] for r in d.receitas if r["mesprev"] == m
                     and r["sit"] in ("Previsto", "Recebido parcial")) if futuro else 0.0
        s_pag = gasto(d, mescx=m, status="Pago", sem_prolabore=True)
        s_pen = gasto(d, mescx=m, status="Pendente", sem_prolabore=True)
        fx = fixas_a_lancar(d, m) if futuro else 0.0
        pc = parcelas_a_vencer(d, m) if futuro else 0.0
        dv = dividas_a_vencer(d, m) if futuro else 0.0
        inv = sum(i["valor"] for i in d.invest if i["mes"] == m and i["tipo"] == "Aporte") - \
            sum(i["valor"] for i in d.invest if i["mes"] == m and i["tipo"] == "Resgate")
        tot = s_pag + s_pen + fx + pc + dv
        res = e_rec + e_prev - tot - inv
        ini = saldo
        saldo = saldo + res
        out.append(dict(mes=m, saldo_inicial=ini, entradas=e_rec, a_receber=e_prev,
                        pagas=s_pag, pendentes=s_pen, fixas=fx, parcelas=pc, dividas=dv,
                        saidas=tot, investimentos=inv, resultado=res, saldo_final=saldo,
                        faturas=gasto(d, mescx=m, status="Pendente", forma="Crédito", sem_prolabore=True)))
    return out


def calendario(d: Dados):
    out = []
    for f in fluxo(d):
        outras = max(0.0, f["pendentes"] - f["faturas"])
        comp = f["faturas"] + f["parcelas"] + f["dividas"] + f["fixas"] + outras
        out.append(dict(mes=f["mes"], faturas=f["faturas"], parcelamentos=f["parcelas"] + f["dividas"],
                        fixas=f["fixas"], outras=outras, comprometido=comp,
                        previsto=f["a_receber"], folga=f["a_receber"] - comp,
                        saldo=f["saldo_final"]))
    return out


# ---------------------------------------------------------------------------
# Regras 1 e 2
# ---------------------------------------------------------------------------
def regra18(d: Dados):
    pct = num(d.params.get("PCT_INVEST")) or 0.18
    acd = aci = 0.0
    out = []
    for m in C.meses_quadro():
        base = recebido(d, mes=m, base="b18")
        dest = base * pct
        inv = sum(i["valor"] for i in d.invest if i["mes"] == m and i["tipo"] == "Aporte"
                  and i["classe"] == "Regra 18%") + gasto(d, mes=m, centro="Pessoal", cats=["Dízimo (18%)"])
        acd += dest
        aci += inv
        out.append(dict(mes=m, total=recebido(d, mes=m, so_externa=True), base=base, destinado=dest,
                        investido=inv, acum_destinado=acd, acum_investido=aci, disponivel=acd - aci))
    return out


def premiacoes(d: Dados):
    div = num(d.params.get("DIV_PREMIO")) or 30
    return [dict(mes=m, base=recebido(d, mes=m, base="bpre"),
                 referencia=recebido(d, mes=m, base="bpre") / div,
                 entregue=gasto(d, mes=m, centro="Pessoal", cats=["Primícias (÷30)"])) for m in C.meses_quadro()]


# ---------------------------------------------------------------------------
# Escritório / capital de giro
# ---------------------------------------------------------------------------
def capital_giro(d: Dados):
    n = int(num(d.params.get("MESES_MEDIA")) or 6)
    meses = [add_meses(d.mes_ref, -i) for i in range(1, 13)]
    linhas = []
    for m in meses:
        rec = recebido(d, mes=m, centro="Escritório", so_externa=True)
        op = gasto(d, mes=m, centro="Escritório", cat_excl=C.CAT_ESC_NAO_OPERACIONAL)
        fin = gasto(d, mes=m, centro="Escritório", tipos=C.TIPOS_CUSTO_FINANCEIRO)
        pl = gasto(d, mes=m, centro="Escritório", cats=["Pró-labore"])
        linhas.append(dict(mes=m, recebimentos=rec, operacionais=op, financeiros=fin,
                           prolabore=pl, resultado=rec - op, apos_prolabore=rec - op - pl))
    jan = linhas[:n]
    rec_l = [x["recebimentos"] for x in jan]
    op_l = [x["operacionais"] for x in jan]
    media_rec = statistics.mean(rec_l) if rec_l else 0.0
    desvio = statistics.stdev(rec_l) if len(rec_l) > 1 else 0.0
    media_op = statistics.mean(op_l) if op_l else 0.0
    caixa = num(d.params.get("SALDO_CAIXA_PJ"))
    meta_meses = int(num(d.params.get("META_GIRO_MESES")) or 3)
    reforco = max(0.0, media_op * meta_meses - caixa) / 12
    conservador = max(0.0, media_rec - desvio)
    pend = sum(r["saldo"] for r in d.receitas if r["centro"] == "Escritório"
               and r["sit"] in ("Previsto", "Atrasado", "Recebido parcial"))
    inad = sum(r["saldo"] for r in d.receitas if r["centro"] == "Escritório" and r["sit"] == "Inadimplente")
    esperado = sum(r["vprev"] for r in d.receitas if r["centro"] == "Escritório")
    return dict(
        linhas=linhas, meses_media=n, media_recebimentos=media_rec, desvio=desvio,
        cv=(desvio / media_rec) if media_rec else None, media_operacional=media_op,
        honorarios_pendentes=pend, inadimplente=inad,
        taxa_inadimplencia=(inad / esperado) if esperado else None,
        fixas_escritorio=sum(f["vcentro"] for f in d.fixas if f["centro"] == "Escritório" and f["cat"] != "Pró-labore"),
        caixa_pj=caixa, conservador=conservador, reforco_mensal=reforco,
        retirada_sustentavel=max(0.0, conservador - media_op - reforco),
        cenarios={k: dict(meta=media_op * k, falta=max(0.0, media_op * k - caixa)) for k in (3, 4, 6)},
        dados_suficientes=sum(1 for x in jan if x["recebimentos"] or x["operacionais"]) >= min(3, n),
    )


# ---------------------------------------------------------------------------
# Dívidas
# ---------------------------------------------------------------------------
def dividas_prioridade(d: Dados):
    ativas = [v for v in d.dividas if v["status"] == "Ativa"]
    # parcelamentos com juros embutidos também são dívida
    ativas.sort(key=lambda v: (-v["taxa"], -v["saldo"]))
    lim = num(d.params.get("LIMIAR_TAXA_ALTA_AM")) or 0.03
    rent = num(d.params.get("RENTAB_ESPERADA_AM"))
    out = []
    for i, v in enumerate(ativas, 1):
        out.append(dict(prioridade=i, id=v["id"], credor=v["credor"], tipo=v["tipo"], origem=v["origem"],
                        taxa_am=v["taxa"], taxa_aa=(1 + v["taxa"]) ** 12 - 1 if v["taxa"] else None,
                        saldo=v["saldo"], juros_mes=v["jmes"], parcela=num(v["vparc"]), restantes=v["rest"],
                        cara=v["taxa"] >= lim,
                        vs_investimento=(None if not rent else v["taxa"] - rent)))
    return out


def origem_endividamento(d: Dados):
    """Quanto do endividamento vem de consumo × de falha de fluxo de caixa."""
    acc = {}
    for v in d.dividas:
        if v["status"] == "Ativa":
            k = v["origem"] or "Não informada"
            acc[k] = acc.get(k, 0.0) + v["saldo"]
    for p in d.parcel:
        if p["status"] == "Ativo":
            k = p["origdiv"] or "Não informada"
            acc[k] = acc.get(k, 0.0) + p["saldofut"]
    for r in d.despesas:
        if r["forma"] == "Crédito" and r["status"] == "Pendente" and r["tipo"] not in C.TIPOS_EXCLUIDOS:
            k = r["origdiv"] or "Não informada"
            acc[k] = acc.get(k, 0.0) + r["valor"]
    return dict(sorted(acc.items(), key=lambda kv: -kv[1]))


def endividamento(d: Dados):
    aberto = sum(r["valor"] for r in d.despesas if r["forma"] == "Crédito" and r["status"] == "Pendente"
                 and r["tipo"] not in C.TIPOS_EXCLUIDOS)
    futuras = sum(p["saldofut"] for p in d.parcel)
    div = sum(v["saldo"] for v in d.dividas)
    return dict(faturas_abertas=aberto, parcelas_futuras=futuras, dividas=div,
                total=aberto + futuras + div, juros_mes=sum(v["jmes"] for v in d.dividas))


# ---------------------------------------------------------------------------
# Projeção diária (30/60/90/180 dias)
# ---------------------------------------------------------------------------
def saldo_atual_estimado(d: Dados):
    if d.params.get("SALDO_INICIAL") in (None, ""):
        return None
    s = num(d.params["SALDO_INICIAL"])
    ini = C.MES_INICIAL
    for r in d.receitas:
        if r["ext"] == "S" and r["drec"] and ini <= r["drec"] <= d.ref:
            s += r["vrec_n"]
    for r in d.despesas:
        if r["status"] != "Pago" or r["tipo"] in C.TIPOS_EXCLUIDOS:
            continue
        if r["centro"] == "Escritório" and r["cat"] == "Pró-labore":
            continue
        dc = r["venc"] or r["data"]
        if dc and ini <= dc <= d.ref:
            s -= r["valor"]
    for i in d.invest:
        if i["data"] and ini <= i["data"] <= d.ref:
            s += -i["valor"] if i["tipo"] == "Aporte" else (i["valor"] if i["tipo"] == "Resgate" else 0)
    return s


def eventos_futuros(d: Dados, ate: dt.date, ponderar=False):
    ev = []
    ref = d.ref
    for r in d.receitas:
        if r["sit"] in ("Previsto", "Recebido parcial") and r["dprev"] and ref < r["dprev"] <= ate:
            v = r["pond"] if ponderar else r["saldo"]
            ev.append((r["dprev"], v, f"Receber: {r['cliente'] or r['tipo']}"))
    for r in d.despesas:
        if r["status"] == "Pendente" and r["tipo"] not in C.TIPOS_EXCLUIDOS \
                and not (r["centro"] == "Escritório" and r["cat"] == "Pró-labore"):
            dc = r["venc"] or r["data"]
            if dc and dc <= ate:
                ev.append((max(dc, ref + dt.timedelta(days=1)) if dc <= ref else dc, -r["valor"],
                           f"Pagar: {r['desc']}" + (" (vencida)" if dc <= ref else "")))
    venc_cartao = {c["nome"]: c["venc"] for c in d.cartoes}
    m = d.mes_ref
    while m <= ate:
        for f in d.fixas:
            if f["ativa"] == "S" and (not f["ini"] or f["ini"] <= m) and (not f["fim"] or f["fim"] >= m) \
                    and f["cat"] != "Pró-labore" and not _lancado(d, f["id"], m):
                dd = dia_no_mes(m, f["dia"])
                if ref < dd <= ate:
                    ev.append((dd, -f["vcentro"], f"Conta fixa: {f['desc']}"))
        for p in parcelas_a_vencer(d, m, itens=True):
            dd = dia_no_mes(m, venc_cartao.get(p["credor"], 10))
            if ref < dd <= ate:
                ev.append((dd, -p["vparc"], f"Parcela: {p['desc']}"))
        for v in dividas_a_vencer(d, m, itens=True):
            dd = dia_no_mes(m, venc_cartao.get(v["viacartao"], 10))
            if ref < dd <= ate:
                ev.append((dd, -num(v["vparc"]), f"Dívida: {v['credor']}"))
        m = add_meses(m, 1)
    ev.sort(key=lambda e: e[0])
    return ev


def projecao(d: Dados, dias=(30, 60, 90, 180), saldo_atual=None, ponderar=False):
    s0 = saldo_atual if saldo_atual is not None else saldo_atual_estimado(d)
    out = []
    for n in dias:
        ate = d.ref + dt.timedelta(days=n)
        ev = eventos_futuros(d, ate, ponderar)
        ent = sum(v for _, v, _ in ev if v > 0)
        sai = -sum(v for _, v, _ in ev if v < 0)
        menor, quando, s = (s0 or 0.0), d.ref, (s0 or 0.0)
        for data, v, _ in ev:
            s += v
            if s < menor:
                menor, quando = s, data
        out.append(dict(dias=n, ate=ate, entradas=ent, saidas=sai, saldo_inicial=s0,
                        saldo_final=(s0 or 0.0) + ent - sai if s0 is not None else None,
                        menor_saldo=menor if s0 is not None else None, data_menor=quando,
                        negativo=(s0 is not None and menor < 0)))
    return out


# ---------------------------------------------------------------------------
# Avaliação de compra
# ---------------------------------------------------------------------------
def avaliar_compra(d: Dados, valor: float, parcelas: int = 1, centro="Pessoal",
                   essencial=False, inicio: dt.date | None = None, saldo_atual=None, descricao="a compra"):
    parcelas = max(1, int(parcelas))
    pmt = valor / parcelas
    inicio = mes_de(inicio) if inicio else add_meses(d.mes_ref, 1 if parcelas > 1 else 0)
    fl = fluxo(d)
    idx = {f["mes"]: f for f in fl}
    mes_atual = idx.get(d.mes_ref)
    prox = idx.get(add_meses(d.mes_ref, 1))
    end = endividamento(d)
    caras = [x for x in dividas_prioridade(d) if x["cara"]]
    giro = capital_giro(d)
    fixas_mensais = sum(f["vcentro"] for f in d.fixas if f["cat"] != "Pró-labore")
    colchao = num(d.params.get("COLCHAO_MINIMO")) or fixas_mensais
    s_atual = saldo_atual if saldo_atual is not None else saldo_atual_estimado(d)

    horizonte = [add_meses(d.mes_ref, i) for i in range(0, max(6, parcelas + 1))]
    sem, com, acum = [], [], 0.0
    for m in horizonte:
        f = idx.get(m)
        if not f:
            continue
        if inicio <= m < add_meses(inicio, parcelas):
            acum += pmt
        sem.append((m, f["saldo_final"]))
        com.append((m, f["saldo_final"] - acum))
    min_com = min((s for _, s in com), default=None)
    mes_min = next((m for m, s in com if s == min_com), None)
    receita_media = giro["media_recebimentos"] + sum(recebido(d, mes=add_meses(d.mes_ref, -i), centro="Pessoal", so_externa=True) for i in range(1, 4)) / 3
    parcelas_mes = (prox["parcelas"] + prox["dividas"]) if prox else 0.0
    comprometimento = ((parcelas_mes + pmt) / receita_media) if receita_media else None

    motivos_v, motivos_a = [], []
    dados_ok = d.params.get("SALDO_INICIAL") not in (None, "") and (d.receitas or d.despesas)
    if not dados_ok:
        motivos_a.append("a central ainda não tem saldo inicial e lançamentos suficientes — a análise é parcial")
    if min_com is not None and min_com < 0:
        motivos_v.append(f"com a compra, o saldo projetado fica negativo em {mes_min:%m/%Y} ({brl(min_com)})")
    if caras and not essencial:
        motivos_v.append(f"existem {len(caras)} dívida(s) com juros acima do limite (a mais cara: "
                         f"{caras[0]['credor']}, {caras[0]['taxa_am']:.2%} a.m.)")
    if mes_atual and mes_atual["saldo_final"] < 0:
        motivos_v.append("o mês atual já fecha negativo")
    if min_com is not None and 0 <= min_com < colchao:
        motivos_a.append(f"o menor saldo projetado ({brl(min_com)}) fica abaixo do colchão mínimo ({brl(colchao)})")
    if comprometimento is not None and comprometimento > 0.30:
        motivos_a.append(f"parcelas passariam a comprometer {comprometimento:.0%} da receita média")
    if end["total"] > 0 and not essencial:
        motivos_a.append(f"você ainda carrega {brl(end['total'])} de endividamento")
    if any(f["saldo_final"] < 0 for f in fl if d.mes_ref <= f["mes"] < add_meses(d.mes_ref, 6)):
        motivos_a.append("já existe mês projetado com caixa negativo mesmo sem a compra")

    cor = "VERMELHO" if motivos_v else ("AMARELO" if motivos_a else "VERDE")
    rec = {"VERDE": "Pode comprar, dentro do orçamento.",
           "AMARELO": "Possível, mas com cautela: prefira aguardar ou pagar à vista com folga garantida.",
           "VERMELHO": "Não compre neste momento."}[cor]
    comprometido_mes = (mes_atual["saidas"] if mes_atual else 0.0)
    disponivel_real = (mes_atual["saldo_final"] if mes_atual else None)
    texto = [f"Carol, considerando seus compromissos financeiros, você já possui {brl(comprometido_mes)} "
             f"comprometidos neste mês."]
    if disponivel_real is not None:
        texto.append(f"Sua disponibilidade real projetada para o fim do mês é de {brl(disponivel_real)}.")
    texto.append(f"Você possui {brl(end['total'])} em dívidas, faturas abertas e parcelas futuras.")
    if prox:
        texto.append(f"Recebimentos previstos para o próximo mês: {brl(prox['a_receber'])}; "
                     f"saldo projetado do próximo mês: {brl(prox['saldo_final'])}.")
    texto.append(f"{descricao.capitalize()} comprometeria {brl(pmt)} por mês durante {parcelas} mês(es).")
    texto.append(f"Recomendação ({cor}): {rec}")
    return dict(cor=cor, recomendacao=rec, parcela=pmt, inicio=inicio, motivos_vermelho=motivos_v,
                motivos_amarelo=motivos_a, saldo_atual=s_atual, saldo_sem=sem, saldo_com=com,
                menor_saldo_com=min_com, comprometimento=comprometimento, endividamento=end,
                texto=" ".join(texto), limite_cartao_considerado=False)


# ---------------------------------------------------------------------------
# Diagnóstico de dados faltantes
# ---------------------------------------------------------------------------
def diagnostico(d: Dados):
    falta = []
    p = d.params
    if p.get("SALDO_INICIAL") in (None, ""):
        falta.append("Saldo consolidado das contas em 01/12/2026 (extratos de todas as contas PF e PJ).")
    if p.get("SALDO_CAIXA_PJ") in (None, ""):
        falta.append("Saldo atual do caixa do escritório (conta PJ ou conta usada pelo escritório).")
    if not d.cartoes:
        falta.append("Cadastro dos cartões: nome, banco, limite, dia de fechamento/vencimento, juros do rotativo e do parcelamento.")
    for c in d.cartoes:
        if not c.get("ultfat"):
            falta.append(f"Faturas do cartão '{c['nome']}' (ao menos as 3 últimas, em PDF/CSV/OFX).")
    if not d.dividas:
        falta.append("Contratos/extratos de empréstimos, refinanciamentos e parcelamentos de fatura (valor, taxa, parcelas, saldo).")
    if not d.fixas:
        falta.append("Lista de despesas fixas (moradia, plano de saúde, academia, mãe, filho, cabelo, contas da casa, escritório).")
    if not any(r["centro"] == "Escritório" for r in d.receitas):
        falta.append("Recebimentos do escritório dos últimos 6–12 meses e honorários a receber (contratos/parcelas).")
    if not any(r["centro"] == "Pessoal" for r in d.receitas):
        falta.append("Outras entradas pessoais (transferências, rendimentos, outras rendas).")
    if not d.invest and p.get("SALDO_RESERVA_INICIAL") in (None, ""):
        falta.append("Investimentos e reservas existentes (extrato da corretora/banco).")
    if p.get("META_RESERVA_MESES") in (None, ""):
        falta.append("Decisão: meta da reserva de emergência (em meses de custo pessoal).")
    if p.get("RENTAB_ESPERADA_AM") in (None, ""):
        falta.append("Perfil de investidor (suitability) e objetivos de curto/médio/longo prazo.")
    pend = sum(1 for r in d.despesas if r["cat"] == C.PENDENTE or r["classif"] in ("PENDENTE", "Sugerida"))
    if pend:
        falta.append(f"Confirmar a classificação de {pend} lançamento(s) sugeridos/pendentes.")
    sem_origem = sum(1 for v in d.dividas if v["status"] == "Ativa" and not v["origem"])
    if sem_origem:
        falta.append(f"Informar a origem (consumo × atraso de recebimentos) de {sem_origem} dívida(s).")
    return falta
