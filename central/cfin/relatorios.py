"""Exportação para o app e relatórios em texto (Markdown)."""
from __future__ import annotations

import datetime as dt
import json

from . import config as C
from . import motor as M
from .motor import add_meses, brl, num

CENTRO_ESCOPO = {"Pessoal": "pessoal", "Filho": "filho", "Escritório": "escritorio"}

# Categoria da central -> (categoria, subcategoria) padrão do app, para não
# criar categorias duplicadas no app. O que não estiver aqui vai com o nome da
# central (o app cria a categoria marcada com 📥).
APP_DE_CENTRAL = {
    ("Pessoal", "Moradia"): ("Moradia", "Aluguel"), ("Pessoal", "Energia"): ("Moradia", "Luz"),
    ("Pessoal", "Água"): ("Moradia", "Água"), ("Pessoal", "Internet"): ("Moradia", "Internet"),
    ("Pessoal", "Alimentação"): ("Alimentação", None), ("Pessoal", "Supermercado"): ("Alimentação", "Mercado"),
    ("Pessoal", "Restaurantes"): ("Alimentação", "Restaurante/iFood"),
    ("Pessoal", "Transporte"): ("Transporte", None), ("Pessoal", "Combustível"): ("Transporte", "Combustível"),
    ("Pessoal", "Plano de saúde"): ("Saúde", "Plano de saúde"), ("Pessoal", "Academia"): ("Saúde", "Academia"),
    ("Pessoal", "Saúde (farmácia/consultas)"): ("Saúde", "Farmácia"),
    ("Pessoal", "Lazer"): ("Lazer", None), ("Pessoal", "Cabelo"): ("Beleza", "Salão"),
    ("Pessoal", "Beleza e cuidados pessoais"): ("Beleza", None), ("Pessoal", "Outras despesas"): ("Outros", None),
    ("Escritório", "Custas processuais"): ("Custas processuais", "Custas"),
    ("Escritório", "Softwares jurídicos"): ("Software/Assinaturas", "Sistema jurídico"),
    ("Escritório", "Sistemas de gestão"): ("Software/Assinaturas", "Outros"),
    ("Escritório", "Assinaturas"): ("Software/Assinaturas", "Outros"),
    ("Escritório", "Internet e telefone"): ("Internet/Telefonia", None),
    ("Escritório", "Marketing"): ("Marketing", None),
    ("Escritório", "Anúncios e tráfego pago"): ("Marketing", "Tráfego pago"),
    ("Escritório", "Meta Ads"): ("Marketing", "Tráfego pago"), ("Escritório", "Google Ads"): ("Marketing", "Tráfego pago"),
    ("Escritório", "Material de escritório"): ("Material", "Papelaria"),
    ("Escritório", "Impostos"): ("Impostos", "DAS/Simples"), ("Escritório", "Contabilidade"): ("Impostos", "Contador"),
    ("Escritório", "Outras despesas"): ("Outros", None),
    ("Filho", "Escola e educação"): ("Escola", "Mensalidade"), ("Filho", "Plano de saúde"): ("Saúde", "Plano de saúde"),
    ("Filho", "Medicamentos"): ("Saúde", "Farmácia/Remédios"), ("Filho", "Consultas"): ("Saúde", "Pediatra"),
    ("Filho", "Alimentação"): ("Alimentação", None), ("Filho", "Vestuário"): ("Vestuário", None),
    ("Filho", "Fraldas e higiene"): ("Cuidados", "Fraldas"), ("Filho", "Brinquedos"): ("Lazer", "Brinquedos"),
    ("Filho", "Lazer"): ("Lazer", None), ("Filho", "Festas e comemorações"): ("Lazer", "Festas"),
    ("Filho", "Despesas extraordinárias"): ("Outros", None),
}


def cat_app(centro, cat, sub=None):
    c, s = APP_DE_CENTRAL.get((centro, cat), (cat, None))
    return c, (s or sub)
FORMA_METODO = {"Pix": "pix", "Débito": "debito", "Crédito": "credito", "Dinheiro": "dinheiro",
                "Boleto": "debito", "Transferência": "pix", "Débito automático": "debito"}


# ---------------------------------------------------------------------------
# Central -> app (pacote de intercâmbio "cfin-intercambio")
# ---------------------------------------------------------------------------
def pacote_para_app(d: M.Dados, desde: dt.date | None = None) -> dict:
    """Só envia o que NÃO veio do app (evita eco) e usa IDs estáveis (extId)
    para o app ignorar o que já tem."""
    lanc = []
    for r in d.despesas:
        if r["origem"] == "App Caixa da Carol" or r["tipo"] in C.TIPOS_EXCLUIDOS or not r["data"]:
            continue
        if desde and r["data"] < desde:
            continue
        fat = None
        if r["forma"] == "Crédito" and r["mesfat"]:
            fat = add_meses(M.mes_de(r["mesfat"]), -1).strftime("%Y-%m")  # app usa o mês do fechamento
        pn = pt = None
        if r["parc"] and "/" in str(r["parc"]):
            pn, pt = (int(x) for x in str(r["parc"]).split("/")[:2])
        cat, sub = cat_app(r["centro"], r["cat"], r["sub"])
        lanc.append(dict(extId=f"CFIN-{r['id']}", tipo="expense", data=r["data"].isoformat(),
                         valor=round(r["valor"], 2), descricao=r["desc"], escopo=CENTRO_ESCOPO[r["centro"]],
                         categoria=cat, subcategoria=sub, categoriaCentral=r["cat"], forma=FORMA_METODO.get(r["forma"], "pix"),
                         conta=r["conta"] if r["forma"] != "Crédito" else None,
                         cartao=r["conta"] if r["forma"] == "Crédito" else None,
                         faturaMes=fat, parcelaNum=pn, parcelaTotal=pt, pago=r["status"] == "Pago",
                         natureza=r["tipo"]))
    for r in d.receitas:
        if r["origem"] == "App Caixa da Carol" or r["vrec_n"] <= 0 or not r["drec"]:
            continue
        if desde and r["drec"] < desde:
            continue
        lanc.append(dict(extId=f"CFIN-{r['id']}", tipo="income", data=r["drec"].isoformat(),
                         valor=round(r["vrec_n"], 2), descricao=f"{r['tipo']} — {r['cliente'] or ''}".strip(" —"),
                         escopo="escritorio" if r["centro"] == "Escritório" else "pessoal",
                         categoria=r["tipo"], forma=FORMA_METODO.get(r["forma"], "pix"), conta=r["conta"]))
    cartoes = [dict(nome=c["nome"], limite=num(c["limite"]) or None, diaFechamento=c["fech"],
                    diaVencimento=c["venc"]) for c in d.cartoes]
    fixas = [dict(extId=f"CFIN-{f['id']}", nome=f["desc"], valor=num(f["valor"]), diaVencimento=f["dia"],
                  escopo=CENTRO_ESCOPO.get(f["centro"], "pessoal"),
                  categoria=cat_app(f["centro"], f["cat"])[0], subcategoria=cat_app(f["centro"], f["cat"])[1],
                  forma=FORMA_METODO.get(f["forma"], "pix"), ativa=f["ativa"] == "S")
             for f in d.fixas if not str(f["id"]).startswith("APPFX-")]
    reserva = [dict(extId=f"CFIN-{i['id']}", data=i["data"].isoformat(), tipo="aporte" if i["tipo"] == "Aporte" else "retirada",
                    valor=i["valor"], nota=f"{i['produto'] or ''} (central)")
               for i in d.invest if i["classe"] == "Reserva de emergência" and i["tipo"] in ("Aporte", "Resgate")
               and not str(i["id"]).startswith("APPRS-") and i["data"]]
    return dict(formato="cfin-intercambio", versao=1, origem="central-financeira-2027",
                geradoEm=dt.datetime.now().isoformat(timespec="seconds"),
                cartoes=cartoes, lancamentos=lanc, contasFixas=fixas, reserva=reserva)


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------
def tabela(linhas, cab):
    out = ["| " + " | ".join(cab) + " |", "|" + "|".join("---" for _ in cab) + "|"]
    out += ["| " + " | ".join(str(c) for c in l) + " |" for l in linhas]
    return "\n".join(out)


def texto_calendario(d: M.Dados, so_futuro=True):
    linhas = []
    for c in M.calendario(d):
        if so_futuro and c["mes"] < d.mes_ref:
            continue
        linhas.append([f"{c['mes']:%m/%Y}", brl(c["faturas"]), brl(c["parcelamentos"]), brl(c["fixas"]),
                       brl(c["outras"]), brl(c["comprometido"]), brl(c["previsto"]), brl(c["saldo"])])
    return tabela(linhas, ["Mês", "Faturas", "Parcelamentos/dívidas", "Despesas fixas", "Outras",
                           "Total comprometido", "Recebimentos previstos", "Saldo projetado"])


def fechamento(d: M.Dados, mes: dt.date) -> str:
    mes = M.mes_de(mes)
    ant = add_meses(mes, -1)
    prox = add_meses(mes, 1)
    fl = {f["mes"]: f for f in M.fluxo(d)}
    f = fl.get(mes, {})
    fa = fl.get(ant, {})
    contratado = sum(r["vprev"] for r in d.receitas if r["mesprev"] == mes)
    rec = M.recebido(d, mes=mes, so_externa=True)
    rec_esc = M.recebido(d, mes=mes, centro="Escritório", so_externa=True)
    g = {c: M.gasto(d, mes=mes, centro=c) for c in C.CENTROS}
    prol = M.gasto(d, mes=mes, centro="Escritório", cats=["Pró-labore"])
    gasto_tot = sum(g.values()) - prol
    juros = M.gasto(d, mes=mes, tipos=C.TIPOS_CUSTO_FINANCEIRO)
    anuncios = M.gasto(d, mes=mes, centro="Escritório", cats=C.CAT_ESC_ANUNCIOS)
    softw = M.gasto(d, mes=mes, centro="Escritório", cats=C.CAT_ESC_SOFTWARE)
    impostos = M.gasto(d, mes=mes, centro="Escritório", cats=["Impostos"])
    ofertas = M.gasto(d, mes=mes, centro="Pessoal", cats=["Ofertas e contribuições"])
    op_esc = M.gasto(d, mes=mes, centro="Escritório", cat_excl=C.CAT_ESC_NAO_OPERACIONAL)
    r18 = next((x for x in M.regra18(d) if x["mes"] == mes), None)
    prem = next((x for x in M.premiacoes(d) if x["mes"] == mes), None)
    end = M.endividamento(d)
    giro = M.capital_giro(d)
    divs = M.dividas_prioridade(d)
    guardado = sum(i["valor"] for i in d.invest if i["mes"] == mes and i["tipo"] == "Aporte") - \
        sum(i["valor"] for i in d.invest if i["mes"] == mes and i["tipo"] == "Resgate")

    # por categoria
    cats = {}
    for r in d.despesas:
        if r["mes"] == mes and r["tipo"] not in C.TIPOS_EXCLUIDOS:
            k = (r["centro"], r["cat"])
            cats[k] = cats.get(k, 0.0) + r["valor"]
    top = sorted(cats.items(), key=lambda kv: -kv[1])
    def natureza(centro, nat):
        return sum(r["valor"] for r in d.despesas if r["mes"] == mes and r["centro"] == centro
                   and r["nat"] == nat and r["tipo"] not in C.TIPOS_EXCLUIDOS)
    reduziveis = [(k, v) for k, v in top if k[0] == "Pessoal" and k[1] in
                  ("Restaurantes", "Lazer", "Compras pessoais", "Vestuário", "Beleza e cuidados pessoais",
                   "Cabelo", "Outras despesas")]
    cal = [c for c in M.calendario(d) if c["mes"] >= prox][:6]
    prox_f = fl.get(prox, {})

    L = [f"# Fechamento financeiro — {mes:%m/%Y}", "",
         f"_Gerado em {dt.datetime.now():%d/%m/%Y %H:%M} a partir da CENTRAL_FINANCEIRA_2027.xlsx. "
         "Somente dados registrados — nada estimado sem indicação._", ""]
    if not (d.receitas or d.despesas):
        L += ["> ⚠ A central ainda não tem lançamentos. Este relatório fica completo após o diagnóstico.", ""]
    L += ["## Resumo em 12 respostas", tabela([
        ["1. Quanto você ganhou (contratado/previsto no mês)", brl(contratado)],
        ["2. Quanto efetivamente recebeu", brl(rec)],
        ["3. Quanto gastou (consolidado, sem pró-labore)", brl(gasto_tot)],
        ["4. Onde gastou", "ver tabela 'Para onde foi o dinheiro'"],
        ["5. Quanto pagou de juros, IOF, multas e tarifas", brl(juros)],
        ["6. Quanto gastou com anúncios", brl(anuncios)],
        ["7. Quanto gastou com seu filho", brl(g["Filho"])],
        ["8. Quanto gastou pessoalmente", brl(g["Pessoal"])],
        ["9. Quanto custou manter o escritório (operacional)", brl(op_esc)],
        ["10. Quanto conseguiu guardar (aportes − resgates)", brl(guardado)],
        ["11. Quanto está devendo (faturas + parcelas + dívidas)", brl(end["total"])],
        ["12. Quanto poderá gastar no próximo mês (saldo projetado)", brl(prox_f.get("saldo_final", 0.0))],
    ], ["Pergunta", "Valor"]), ""]

    L += ["## Visão geral", tabela([
        ["Receitas recebidas", brl(rec), brl(fa.get("entradas", 0.0))],
        ["Saídas do mês (caixa)", brl(f.get("saidas", 0.0)), brl(fa.get("saidas", 0.0))],
        ["Resultado do mês", brl(f.get("resultado", 0.0)), brl(fa.get("resultado", 0.0))],
        ["Saldo final projetado", brl(f.get("saldo_final", 0.0)), brl(fa.get("saldo_final", 0.0))],
        ["Endividamento total (hoje)", brl(end["total"]), "—"],
    ], ["Indicador", f"{mes:%m/%Y}", f"{ant:%m/%Y}"]), ""]

    L += ["## Para onde foi o dinheiro", tabela([[c, cat, brl(v)] for (c, cat), v in top[:25]] or [["—", "—", "—"]],
                                               ["Centro", "Categoria", "Valor"]), ""]

    L += ["## Pessoal", tabela([
        ["Total gasto", brl(g["Pessoal"])],
        ["Fixos", brl(natureza("Pessoal", "Fixa"))],
        ["Variáveis", brl(natureza("Pessoal", "Variável"))],
        ["Extraordinários", brl(natureza("Pessoal", "Extraordinária"))],
        ["Ofertas e contribuições", brl(ofertas)],
        ["Gastos com seu filho", brl(g["Filho"])],
    ], ["Item", "Valor"]), ""]
    if reduziveis:
        L += ["**Gastos pessoais que podem ser reduzidos:** " + "; ".join(f"{k[1]} {brl(v)}" for k, v in reduziveis), ""]

    L += ["## Escritório", tabela([
        ["Faturamento (contratado no mês)", brl(sum(r['vprev'] for r in d.receitas if r['mesprev'] == mes and r['centro'] == 'Escritório'))],
        ["Recebimentos efetivos", brl(rec_esc)],
        ["Despesas operacionais", brl(op_esc)],
        ["Anúncios e marketing", brl(anuncios)],
        ["Softwares e assinaturas", brl(softw)],
        ["Impostos", brl(impostos)],
        ["Lucro operacional estimado", brl(rec_esc - op_esc)],
        ["Pró-labore retirado", brl(prol)],
        ["Caixa do escritório (informado)", brl(giro["caixa_pj"])],
        ["Retirada máxima sustentável (média)", brl(giro["retirada_sustentavel"]) if giro["dados_suficientes"] else "dados insuficientes"],
    ], ["Item", "Valor"]), ""]

    L += ["## Cartões e dívidas", tabela([
        ["Faturas lançadas e não pagas", brl(end["faturas_abertas"])],
        ["Parcelas futuras", brl(end["parcelas_futuras"])],
        ["Saldo de dívidas/refinanciamentos", brl(end["dividas"])],
        ["Juros estimados por mês nas dívidas ativas", brl(end["juros_mes"])],
        ["Custo financeiro pago no mês", brl(juros)],
    ], ["Item", "Valor"]), ""]
    if divs:
        L += ["**Prioridade de quitação (maior taxa primeiro):**", "",
              tabela([[x["prioridade"], x["credor"], x["tipo"], f"{x['taxa_am']:.2%}", brl(x["saldo"]), brl(x["juros_mes"])]
                      for x in divs], ["#", "Credor", "Tipo", "Taxa a.m.", "Saldo", "Juros/mês"]), ""]
    org = M.origem_endividamento(d)
    if org:
        L += ["**Origem do endividamento:** " + "; ".join(f"{k}: {brl(v)}" for k, v in org.items()), ""]
    L += ["**Projeção dos próximos meses:**", "", texto_calendario(d), ""]

    L += ["## Investimentos (Regra 1 — 18%)", tabela([
        ["Valor correspondente aos 18%", brl(r18["destinado"] if r18 else 0.0)],
        ["Efetivamente investido no mês", brl(r18["investido"] if r18 else 0.0)],
        ["Acumulado destinado", brl(r18["acum_destinado"] if r18 else 0.0)],
        ["Acumulado investido", brl(r18["acum_investido"] if r18 else 0.0)],
        ["Ainda disponível para investir", brl(r18["disponivel"] if r18 else 0.0)],
    ], ["Item", "Valor"]), ""]
    if prem:
        L += [f"**Premiação (Regra 2):** base {brl(prem['base'])} ÷ {num(d.params.get('DIV_PREMIO')) or 30:.0f} = "
              f"referência {brl(prem['referencia'])} — aguardando sua confirmação; não foi lançada como despesa.", ""]

    # Plano de ação
    acoes = []
    caras = [x for x in divs if x["cara"]]
    if caras:
        acoes.append(f"Priorizar a quitação de **{caras[0]['credor']}** ({caras[0]['taxa_am']:.2%} a.m.) antes de novos aportes.")
    neg = [c for c in cal if c["saldo"] < 0]
    if neg:
        meses_neg = ", ".join(c["mes"].strftime("%m/%Y") for c in neg)
        acoes.append(f"Caixa projetado negativo em {meses_neg}: "
                     "segurar gastos variáveis e cobrar recebimentos atrasados.")
    atrasado = sum(r["saldo"] for r in d.receitas if r["sit"] == "Atrasado")
    if atrasado:
        acoes.append(f"Cobrar {brl(atrasado)} em honorários atrasados.")
    if reduziveis:
        acoes.append("Reduzir: " + ", ".join(k[1] for k, _ in reduziveis[:3]) + ".")
    if juros:
        acoes.append(f"Eliminar a origem dos {brl(juros)} em custos financeiros (rotativo/atrasos).")
    if r18 and r18["disponivel"] > 0 and not caras:
        acoes.append(f"Aplicar {brl(r18['disponivel'])} pendentes da regra dos 18% (com sua autorização).")
    pend = sum(1 for r in d.despesas if r["cat"] == C.PENDENTE)
    if pend:
        acoes.append(f"Classificar {pend} lançamento(s) pendente(s).")
    L += ["## Plano de ação para o próximo mês", ""]
    L += [f"{i}. {a}" for i, a in enumerate(acoes, 1)] or ["(sem dados suficientes para recomendações)"]
    L += ["", f"**Quanto pode gastar em {prox:%m/%Y} (saldo projetado):** {brl(prox_f.get('saldo_final', 0.0))}",
          f"**Comprometido em {prox:%m/%Y}:** {brl(prox_f.get('saidas', 0.0))}", "",
          "_Orientação educacional; não é recomendação de produto financeiro. "
          "Nenhuma movimentação é executada sem sua autorização._"]
    return "\n".join(L)


def texto_resumo(d: M.Dados, mes=None, saldo_atual=None):
    mes = M.mes_de(mes) if mes else d.mes_ref
    fl = {f["mes"]: f for f in M.fluxo(d)}
    f = fl.get(mes, {})
    end = M.endividamento(d)
    pj = M.projecao(d, saldo_atual=saldo_atual)
    L = [f"Situação em {d.ref:%d/%m/%Y} (mês {mes:%m/%Y})", "",
         tabela([
             ["Entrou no mês", brl(f.get("entradas", 0.0))],
             ["Saiu (pago)", brl(f.get("pagas", 0.0))],
             ["A receber no mês (previsto)", brl(f.get("a_receber", 0.0))],
             ["Atrasado (todos os meses)", brl(sum(r['saldo'] for r in d.receitas if r['sit'] == 'Atrasado'))],
             ["Inadimplente", brl(sum(r['saldo'] for r in d.receitas if r['sit'] == 'Inadimplente'))],
             ["Comprometido no mês", brl(f.get("saidas", 0.0))],
             ["Saldo atual estimado", brl(M.saldo_atual_estimado(d)) if M.saldo_atual_estimado(d) is not None else "informe SALDO_INICIAL"],
             ["Saldo projetado no fim do mês", brl(f.get("saldo_final", 0.0))],
             ["Endividamento total", brl(end["total"])],
         ], ["Indicador", "Valor"]), "", "Projeção diária:", "",
         tabela([[f"{p['dias']} dias", brl(p["entradas"]), brl(p["saidas"]),
                  brl(p["saldo_final"]) if p["saldo_final"] is not None else "—",
                  (f"{brl(p['menor_saldo'])} em {p['data_menor']:%d/%m}" if p["menor_saldo"] is not None else "—"),
                  "🔴" if p["negativo"] else "🟢"] for p in pj],
                ["Horizonte", "Entradas previstas", "Saídas", "Saldo final", "Menor saldo", ""])]
    return "\n".join(L)


def salvar_json(obj, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path
