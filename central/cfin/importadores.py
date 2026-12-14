"""Importação padronizada para a planilha central.

Todo arquivo (fatura, extrato, backup do app, exportação do sistema do
escritório) é primeiro convertido num LOTE normalizado (JSON, formato
"cfin-lote") e só então gravado. Isso permite que o Claude leia um PDF de
qualquer banco, monte o lote e passe pelo mesmo caminho validado.

Garantias:
  * IDs determinísticos -> reimportar o mesmo arquivo não duplica nada;
  * lançamentos com mesma data/valor/descrição e ID diferente NÃO são
    descartados: entram com aviso "possível duplicidade" para conferência;
  * registros existentes só são alterados com aplicar_atualizacoes=True, e
    toda alteração vai para o log (aba 21).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
from pathlib import Path

from . import config as C
from . import planilha as P
from .classificador import classificar, extrair_parcela, normalizar
from .motor import add_meses, mes_de, num


def h(*partes, n=10) -> str:
    return hashlib.sha1("|".join(str(p) for p in partes).encode()).hexdigest()[:n].upper()


def hash_arquivo(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def data_br(s) -> dt.date | None:
    if s in (None, ""):
        return None
    if isinstance(s, dt.datetime):
        return s.date()
    if isinstance(s, dt.date):
        return s
    s = str(s).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def valor_br(s) -> float:
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s or "").strip().replace("R$", "").replace(" ", "").replace(" ", "")
    neg = t.startswith("-") or t.endswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-()+")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return 0.0
    return -v if neg else v


def mes_str(s) -> dt.date | None:
    if not s:
        return None
    if isinstance(s, dt.date):
        return mes_de(s)
    m = re.match(r"(\d{4})-(\d{1,2})", str(s))
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), 1)
    d = data_br(s)
    return mes_de(d) if d else None


# ---------------------------------------------------------------------------
# Leitores de arquivo -> lote
# ---------------------------------------------------------------------------
def ler_ofx(path: Path) -> list[dict]:
    txt = Path(path).read_bytes().decode("latin-1", errors="ignore")
    out = []
    for bloco in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|</BANKTRANLIST>)", txt, re.S | re.I):
        def tag(n):
            m = re.search(rf"<{n}>([^<\r\n]*)", bloco, re.I)
            return m.group(1).strip() if m else None
        d = data_br((tag("DTPOSTED") or "")[:8])
        v = valor_br((tag("TRNAMT") or "0").replace(",", "."))
        desc = " ".join(x for x in (tag("NAME"), tag("MEMO")) if x) or (tag("TRNTYPE") or "")
        out.append(dict(data=d.isoformat() if d else None, descricao=desc, valor=v,
                        id_externo=f"OFX-{tag('FITID')}" if tag("FITID") else None))
    return out


CSV_DATA = ("data", "date", "dt", "data lancamento", "data da compra", "data compra")
CSV_DESC = ("descricao", "description", "title", "lancamento", "estabelecimento", "historico", "detalhe")
CSV_VALOR = ("valor", "amount", "valor (r$)", "valor r$", "valor em r$", "value")


def ler_csv(path: Path) -> list[dict]:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    dial = csv.Sniffer().sniff(txt[:4096], delimiters=";,\t")
    linhas = list(csv.reader(io.StringIO(txt), dial))
    cab_i, mapa = None, {}
    for i, row in enumerate(linhas[:15]):
        norm = [normalizar(c).lower() for c in row]
        di = next((j for j, c in enumerate(norm) if c in CSV_DATA), None)
        de = next((j for j, c in enumerate(norm) if c in CSV_DESC), None)
        va = next((j for j, c in enumerate(norm) if c in CSV_VALOR), None)
        if di is not None and de is not None and va is not None:
            cab_i, mapa = i, dict(data=di, desc=de, valor=va)
            par = next((j for j, c in enumerate(norm) if c.startswith("parcela")), None)
            if par is not None:
                mapa["parc"] = par
            break
    if cab_i is None:
        raise ValueError("Não encontrei as colunas data/descrição/valor no CSV. "
                         "Converta para o formato de lote (ver central/exemplos/lote_fatura_exemplo.json).")
    out = []
    for row in linhas[cab_i + 1:]:
        if len(row) <= max(mapa.values()) or not row[mapa["data"]].strip():
            continue
        d = data_br(row[mapa["data"]])
        desc = row[mapa["desc"]].strip()
        if "parc" in mapa and row[mapa["parc"]].strip():
            desc = f"{desc} {row[mapa['parc']].strip()}"
        out.append(dict(data=d.isoformat() if d else None, descricao=desc, valor=valor_br(row[mapa["valor"]])))
    return out


RX_LINHA_PDF = re.compile(
    r"^(?P<data>\d{2}/\d{2}(?:/\d{2,4})?)\s+(?P<desc>.+?)\s+(?P<valor>-?\s?(?:R\$\s?)?-?\d{1,3}(?:\.\d{3})*,\d{2}-?)\s*$")


def ler_pdf(path: Path, ano_ref: int) -> tuple[list[dict], str]:
    """Extração HEURÍSTICA (linhas 'dd/mm descrição valor'). O resultado é um
    rascunho de lote que precisa de revisão antes de importar."""
    import pdfplumber
    texto = []
    with pdfplumber.open(path) as pdf:
        for pg in pdf.pages:
            texto.append(pg.extract_text() or "")
    full = "\n".join(texto)
    out = []
    for ln in full.splitlines():
        m = RX_LINHA_PDF.match(ln.strip())
        if not m:
            continue
        ds = m.group("data")
        if len(ds) == 5:
            ds = f"{ds}/{ano_ref}"
        d = data_br(ds)
        out.append(dict(data=d.isoformat() if d else None, descricao=m.group("desc").strip(),
                        valor=valor_br(m.group("valor")), _linha_pdf=ln.strip()))
    return out, full


# ---------------------------------------------------------------------------
# Índices da planilha
# ---------------------------------------------------------------------------
def indice_despesas(wb):
    ids, chaves = {}, {}
    for tk in ("pes", "fil", "esc"):
        for r in P.ler_tabela(wb, tk):
            ids[r["id"]] = (tk, r)
            k = (r["data"], round(num(r["vtotal"]), 2), normalizar(r["desc"] or ""), r["conta"], r["parc"])
            chaves.setdefault(k, r["id"])
    return ids, chaves


def registrar_importacao(wb, **kw):
    kw.setdefault("quando", dt.datetime.now().replace(microsecond=0))
    P.inserir(wb, "imp", kw)


def ja_importado(wb, hash_arq) -> dict | None:
    for r in P.ler_tabela(wb, "imp"):
        if r.get("hash") == hash_arq and r.get("status") == "Concluída":
            return r
    return None


# ---------------------------------------------------------------------------
# Lote de fatura / extrato de cartão
# ---------------------------------------------------------------------------
def importar_lote_fatura(wb, lote: dict, aplicar_atualizacoes=False) -> dict:
    cartao = lote.get("cartao") or "Cartão não informado"
    centro_padrao = lote.get("centro_padrao") or "Pessoal"
    mesfat = mes_str(lote.get("mes_fatura"))
    venc = data_br(lote.get("vencimento"))
    if not mesfat and venc:
        mesfat = mes_de(venc)
    if not mesfat:
        raise ValueError("Informe 'mes_fatura' (mês do VENCIMENTO, AAAA-MM) no lote.")
    idimp = "IMP-" + dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + h(cartao, mesfat, n=4)
    ids, chaves = indice_despesas(wb)
    rel = dict(idimp=idimp, cartao=cartao, mes_fatura=mesfat, lidos=0, importados=0, duplicados=0,
               pendentes=0, possiveis_dup=0, por_categoria={}, por_centro={}, custos_financeiros=0.0,
               parcelas_novas=0, pagamentos=0.0, total=0.0, sugestoes=[], novos_parcelamentos=[])

    # cartão no cadastro
    cartoes = {c["nome"]: c for c in P.ler_tabela(wb, "car")}
    if cartao not in cartoes:
        P.inserir(wb, "car", dict(nome=cartao, titular=lote.get("titular"), centro=centro_padrao,
                                  banco=lote.get("banco"), ultfat=mesfat))
        P.registrar_log(wb, "agente", C.ABAS["car"], cartao, "Inclusão", "cadastro", None, cartao,
                        "Cartão encontrado em fatura importada (completar limite, dias e juros).", idimp)
    else:
        c = cartoes[cartao]
        if not c["ultfat"] or mes_de(c["ultfat"]) < mesfat:
            P.atualizar(wb, "car", c["_row"], {"ultfat": mesfat}, "Nova fatura importada", idimp=idimp)

    parcels = {r["id"]: r for r in P.ler_tabela(wb, "par")}
    ocorr = {}
    for i, l in enumerate(lote.get("lancamentos", [])):
        rel["lidos"] += 1
        desc = (l.get("descricao") or "").strip()
        data = data_br(l.get("data"))
        valor = round(num(l.get("valor")), 2)
        pr = l.get("parcela")
        parc = None
        if pr:  # campo explícito do lote: "k/N" (não passa pelo filtro de datas)
            mp = re.match(r"\s*(\d{1,2})\s*(?:/|DE|de)\s*(\d{1,2})\s*$", str(pr))
            if mp and 1 <= int(mp.group(1)) <= int(mp.group(2)):
                parc = (int(mp.group(1)), int(mp.group(2)))
        if not parc:
            parc = extrair_parcela(desc)
        parc_txt = f"{parc[0]}/{parc[1]}" if parc else None
        base_k = (cartao, data, valor, normalizar(desc), parc_txt)
        ocorr[base_k] = ocorr.get(base_k, 0) + 1
        idl = "F-" + (h(l["id_externo"]) if l.get("id_externo") else h(*base_k, ocorr[base_k] if ocorr[base_k] > 1 else ""))
        if idl in ids:
            rel["duplicados"] += 1
            continue
        cl = classificar(desc, centro_padrao)
        tipo = l.get("tipo") or cl["tipo"] or ("Parcela" if parc else "Compra")
        if parc and parc[1] > 1 and tipo == "Compra":
            tipo = "Parcela"
        if valor < 0 and tipo not in ("Pagamento de fatura", "Estorno"):
            tipo = "Estorno"
        centro = l.get("centro") or cl["centro"]
        cat = l.get("categoria") or cl["categoria"]
        classif = "Confirmada" if l.get("categoria") and l.get("centro") else cl["classificacao"]
        if cat not in C.CATEGORIAS.get(centro, []):
            cat, classif = C.PENDENTE, "PENDENTE"
        obs = [x for x in (cl.get("aviso") if classif != "Confirmada" else "", l.get("obs")) if x]
        k = (data, valor, normalizar(desc), cartao, parc_txt)
        if k in chaves:
            obs.append(f"⚠ possível duplicidade com {chaves[k]}")
            rel["possiveis_dup"] += 1

        grupo = None
        id_div = l.get("id_divida")  # parcela de dívida já cadastrada na aba 08: não cria parcelamento novo
        if parc and parc[1] > 1 and not id_div and tipo in ("Parcela", "Anuidade", "Parcelamento de fatura", "Empréstimo", "Refinanciamento"):
            base_desc = normalizar(re.sub(r"\b\d{1,2}\s*(/|DE)\s*\d{1,2}\b", "", desc))
            grupo = "PARC-" + h(cartao, base_desc, data, parc[1], valor)
            if grupo not in parcels:
                novo = dict(id=grupo, credor=cartao, desc=re.sub(r"\s+", " ", base_desc).title(),
                            centro=centro, cat=cat, dcompra=data, vtotal=round(valor * parc[1], 2),
                            n=parc[1], vparc_in=valor, mes1=add_meses(mesfat, -(parc[0] - 1)),
                            origdiv=l.get("origem_divida"), status="Ativo", grupo=grupo,
                            obs="Total estimado = parcela × nº de parcelas (confirme se houve juros).")
                P.inserir(wb, "par", novo)
                parcels[grupo] = novo
                rel["parcelas_novas"] += 1
                rel["novos_parcelamentos"].append(novo)

        rateios = l.get("rateio") or [{"centro": centro, "pct": 1}]
        for rt in rateios:
            c_rt = rt.get("centro", centro)
            cat_rt = rt.get("categoria", cat if c_rt == centro else C.PENDENTE)
            if cat_rt not in C.CATEGORIAS[c_rt]:
                cat_rt = C.PENDENTE
            reg = dict(id=idl if len(rateios) == 1 else f"{idl}-{c_rt[:3].upper()}", data=data, desc=desc,
                       cat=cat_rt, sub=l.get("subcategoria"), tipo=tipo,
                       nat=l.get("natureza") or ("Variável" if tipo in ("Compra", "Parcela") else None),
                       forma="Crédito", conta=cartao, parc=parc_txt, vtotal=valor,
                       rateio=None if len(rateios) == 1 else rt["pct"], venc=venc,
                       status="Pago" if tipo == "Pagamento de fatura" else "Pendente",
                       origdiv=l.get("origem_divida"), mesfat=mesfat, vinc=id_div,
                       grupo=grupo or (idl if len(rateios) > 1 else None),
                       classif=classif if cat_rt != C.PENDENTE else "PENDENTE",
                       origem=lote.get("origem_dado") or "Fatura", idimp=idimp,
                       obs="; ".join(obs) or None)
            P.inserir(wb, C.ABA_CENTRO[c_rt], reg)
            ids[reg["id"]] = (C.ABA_CENTRO[c_rt], reg)
            v_c = valor * num(rt.get("pct", 1))
            if tipo == "Pagamento de fatura":
                rel["pagamentos"] += valor
                continue
            rel["total"] += v_c
            chave_cat = f"{c_rt} · {cat_rt}" if tipo not in C.TIPOS_CUSTO_FINANCEIRO else "Juros e encargos"
            rel["por_categoria"][chave_cat] = rel["por_categoria"].get(chave_cat, 0.0) + v_c
            rel["por_centro"][c_rt] = rel["por_centro"].get(c_rt, 0.0) + v_c
            if tipo in C.TIPOS_CUSTO_FINANCEIRO:
                rel["custos_financeiros"] += v_c
            if cat_rt == C.PENDENTE or classif != "Confirmada":
                rel["sugestoes"].append(dict(id=reg["id"], data=data, desc=desc, valor=v_c,
                                             centro=c_rt, categoria=cat_rt, aviso=cl.get("aviso")))
            if cat_rt == C.PENDENTE:
                rel["pendentes"] += 1
        rel["importados"] += 1

    # resumo da fatura (aba 06)
    fid = "FAT-" + h(cartao, mesfat, n=8)
    if not any(f["id"] == fid for f in P.ler_tabela(wb, "fat")):
        P.inserir(wb, "fat", dict(id=fid, cartao=cartao, mes=mesfat, fech=data_br(lote.get("fechamento")),
                                  venc=venc, total=lote.get("total_fatura"), status="Aberta", idimp=idimp,
                                  obs=lote.get("obs")))
    rel["total_informado"] = lote.get("total_fatura")
    registrar_importacao(wb, id=idimp, arquivo=lote.get("arquivo"), tipo="Fatura de cartão", origem=cartao,
                         periodo=f"{mesfat:%m/%Y}", lidos=rel["lidos"], **{"import": rel["importados"]},
                         dups=rel["duplicados"], pend=rel["pendentes"], total=round(rel["total"], 2),
                         hash=lote.get("hash"), status="Concluída",
                         obs=f"{rel['possiveis_dup']} possível(is) duplicidade(s); {rel['parcelas_novas']} parcelamento(s) novo(s)")
    return rel


# ---------------------------------------------------------------------------
# Extrato bancário (conciliação)
# ---------------------------------------------------------------------------
def _nomes_proprios():
    try:
        with open(C.DADOS / "perfil.json", encoding="utf-8") as f:
            return [normalizar(n) for n in json.load(f).get("nomes_proprios", [])]
    except (FileNotFoundError, ValueError):
        return []


def importar_lote_extrato(wb, lote: dict, aplicar_atualizacoes=True) -> dict:
    """Concilia um extrato: créditos baixam recebimentos previstos; débitos
    baixam despesas pendentes; o que não casar entra como novo lançamento.
    Baixar (marcar recebido/pago) é a finalidade da conciliação e fica no log."""
    conta = lote.get("conta") or "Conta não informada"
    centro_padrao = lote.get("centro_padrao") or "Pessoal"
    idimp = "IMP-" + dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + h(conta, n=4)
    proprios = _nomes_proprios()
    ids, chaves = indice_despesas(wb)
    rec_ids = {r["id"] for r in P.ler_tabela(wb, "rec")}
    rel = dict(idimp=idimp, conta=conta, lidos=0, entradas=0.0, saidas=0.0, conciliados_rec=0,
               conciliados_desp=0, novas_receitas=0, novas_despesas=0, duplicados=0, transferencias=0,
               pendentes=0, faturas_pagas=[])
    receitas = [r for r in P.ler_tabela(wb, "rec")]
    ocorr = {}
    for i, l in enumerate(lote.get("lancamentos", [])):
        rel["lidos"] += 1
        desc = (l.get("descricao") or "").strip()
        data = data_br(l.get("data"))
        v = round(num(l.get("valor")), 2)
        base_k = (conta, data, v, normalizar(desc))
        ocorr[base_k] = ocorr.get(base_k, 0) + 1
        idl = "X-" + (h(l["id_externo"]) if l.get("id_externo") else h(*base_k, ocorr[base_k] if ocorr[base_k] > 1 else ""))
        if idl in ids or idl in rec_ids:
            rel["duplicados"] += 1
            continue
        nd = normalizar(desc)
        interno = any(n and n in nd for n in proprios) or re.search(r"MESMA TITULARIDADE|ENTRE CONTAS|APLICACAO|RESGATE", nd)
        if v > 0:
            rel["entradas"] += v
            alvo = None
            for r in receitas:
                if r["drec"] or r["sitinf"] in ("Cancelado",):
                    continue
                esperado = num(r["vcontr"]) - num(r["desc"])
                if abs(esperado - v) <= 0.01 and r["dprev"] and data and abs((r["dprev"] - data).days) <= 15:
                    alvo = r
                    break
            if alvo and not interno:
                P.atualizar(wb, "rec", alvo["_row"], {"vrec": v, "drec": data, "conta": alvo["conta"] or conta,
                                                    "sitinf": "Recebido"},
                            f"Conciliação com extrato ({desc})", idimp=idimp)
                alvo["drec"] = data
                rel["conciliados_rec"] += 1
                continue
            tipo = ("Transferência entre contas próprias" if interno else
                    "Outros recebimentos" if centro_padrao == "Escritório" else "Transferência recebida (terceiros)")
            P.inserir(wb, "rec", dict(id=idl, centro="Pessoal" if interno or centro_padrao != "Escritório" else "Escritório",
                                      tipo=tipo, cliente=desc, vcontr=v, dprev=data, vrec=v, drec=data,
                                      conta=conta, sitinf="Recebido", origem="Extrato", idimp=idimp,
                                      obs="Sugerido — confirme tipo e cliente."))
            rec_ids.add(idl)
            rel["transferencias" if interno else "novas_receitas"] += 1
            continue
        # débito
        v = -v
        rel["saidas"] += v
        cl = classificar(desc, centro_padrao)
        if cl["tipo"] == "Pagamento de fatura" or re.search(r"FATURA|CARTAO", nd):
            # tenta baixar a fatura correspondente
            for f in P.ler_tabela(wb, "fat"):
                if not f["pago"] and f["total"] and abs(num(f["total"]) - v) <= 0.01:
                    P.atualizar(wb, "fat", f["_row"], {"pago": v, "dpag": data, "status": "Paga"},
                                "Pagamento identificado no extrato", idimp=idimp)
                    n = 0
                    for tk in ("pes", "fil", "esc"):
                        for r in P.ler_tabela(wb, tk):
                            if r["conta"] == f["cartao"] and mes_de(r["mesfat"]) == mes_de(f["mes"]) and r["status"] == "Pendente":
                                wb[P.info(tk)[0]].cell(row=r["_row"], column=list(P.letras(C.COLS_DESPESA)).index("status") + 1, value="Pago")
                                n += 1
                    P.registrar_log(wb, "agente", C.ABAS["car"], f["id"], "Baixa de fatura", "status (lançamentos)",
                                    "Pendente", "Pago", f"{n} lançamento(s) da fatura marcados como pagos", idimp)
                    rel["faturas_pagas"].append(f["id"])
                    break
            tipo = "Pagamento de fatura"
        elif interno:
            tipo = "Transferência interna"
            rel["transferencias"] += 1
        else:
            tipo = cl["tipo"] or "Compra"
            # conciliação com pendente lançado
            achou = False
            for tk in ("pes", "fil", "esc"):
                for r in P.ler_tabela(wb, tk):
                    if r["status"] == "Pendente" and r["forma"] != "Crédito" and abs(num(r["vtotal"]) - v) <= 0.01:
                        dref = r["venc"] or r["data"]
                        if dref and data and abs((dref - data).days) <= 7:
                            P.atualizar(wb, tk, r["_row"], {"status": "Pago", "venc": data},
                                        f"Conciliação com extrato ({desc})", idimp=idimp)
                            achou = True
                            break
                if achou:
                    break
            if achou:
                rel["conciliados_desp"] += 1
                continue
        centro = cl["centro"]
        cat = cl["categoria"] if cl["categoria"] in C.CATEGORIAS[centro] else C.PENDENTE
        forma = l.get("forma") or ("Pix" if "PIX" in nd else "Débito")
        P.inserir(wb, C.ABA_CENTRO[centro], dict(
            id=idl, data=data, desc=desc, cat=cat, tipo=tipo, forma=forma, conta=conta, vtotal=v, venc=data,
            status="Pago", classif="PENDENTE" if cat == C.PENDENTE else "Sugerida", origem="Extrato",
            idimp=idimp, obs=cl.get("aviso") or None))
        rel["novas_despesas"] += 1
        if cat == C.PENDENTE and tipo not in C.TIPOS_EXCLUIDOS:
            rel["pendentes"] += 1
    registrar_importacao(wb, id=idimp, arquivo=lote.get("arquivo"), tipo="Extrato bancário", origem=conta,
                         periodo=lote.get("periodo"), lidos=rel["lidos"],
                         **{"import": rel["novas_receitas"] + rel["novas_despesas"] + rel["transferencias"]},
                         dups=rel["duplicados"], pend=rel["pendentes"], total=round(rel["entradas"] - rel["saidas"], 2),
                         hash=lote.get("hash"), status="Concluída",
                         obs=f"Conciliados: {rel['conciliados_rec']} receitas, {rel['conciliados_desp']} despesas")
    return rel


# ---------------------------------------------------------------------------
# App Caixa da Carol (backup JSON) -> central
# ---------------------------------------------------------------------------
MAPA_CAT_APP = {
    ("pessoal", "Alimentação"): "Alimentação", ("pessoal", "Moradia"): "Moradia",
    ("pessoal", "Transporte"): "Transporte", ("pessoal", "Saúde"): "Saúde (farmácia/consultas)",
    ("pessoal", "Lazer"): "Lazer", ("pessoal", "Beleza"): "Beleza e cuidados pessoais",
    ("pessoal", "Educação"): "Outras despesas", ("pessoal", "Outros"): "Outras despesas",
    ("escritorio", "OAB/Anuidades"): "Despesas administrativas",
    ("escritorio", "Custas processuais"): "Custas processuais",
    ("escritorio", "Software/Assinaturas"): "Softwares jurídicos",
    ("escritorio", "Internet/Telefonia"): "Internet e telefone",
    ("escritorio", "Marketing"): "Marketing", ("escritorio", "Deslocamento"): "Despesas administrativas",
    ("escritorio", "Material"): "Material de escritório", ("escritorio", "Impostos"): "Impostos",
    ("escritorio", "Outros"): "Outras despesas",
    ("filho", "Escola"): "Escola e educação", ("filho", "Saúde"): "Consultas",
    ("filho", "Alimentação"): "Alimentação", ("filho", "Vestuário"): "Vestuário",
    ("filho", "Cuidados"): "Fraldas e higiene", ("filho", "Atividades"): "Escola e educação",
    ("filho", "Lazer"): "Lazer", ("filho", "Outros"): "Despesas extraordinárias",
}
SUB_APP = {
    ("pessoal", "Mercado"): "Supermercado", ("pessoal", "Restaurante/iFood"): "Restaurantes",
    ("pessoal", "Luz"): "Energia", ("pessoal", "Água"): "Água", ("pessoal", "Internet"): "Internet",
    ("pessoal", "Combustível"): "Combustível", ("pessoal", "Plano de saúde"): "Plano de saúde",
    ("pessoal", "Academia"): "Academia", ("pessoal", "Salão"): "Cabelo",
    ("escritorio", "Tráfego pago"): "Anúncios e tráfego pago", ("escritorio", "Sistema jurídico"): "Softwares jurídicos",
    ("escritorio", "IA/ChatGPT"): "Assinaturas", ("escritorio", "Contador"): "Contabilidade",
    ("escritorio", "DAS/Simples"): "Impostos", ("filho", "Fraldas"): "Fraldas e higiene",
    ("filho", "Farmácia/Remédios"): "Medicamentos", ("filho", "Pediatra"): "Consultas",
    ("filho", "Plano de saúde"): "Plano de saúde", ("filho", "Brinquedos"): "Brinquedos",
    ("filho", "Festas"): "Festas e comemorações", ("filho", "Transporte escolar"): "Transporte",
}
ESCOPO_CENTRO = {"pessoal": "Pessoal", "filho": "Filho", "escritorio": "Escritório"}
METODO_FORMA = {"pix": "Pix", "debito": "Débito", "credito": "Crédito", "dinheiro": "Dinheiro"}


def importar_backup_app(wb, backup: dict, aplicar_atualizacoes=False) -> dict:
    if backup.get("app") != "caixa-da-carol" or "dados" not in backup:
        raise ValueError("Arquivo não é um backup do Caixa da Carol (Ajustes → Backup JSON).")
    d = backup["dados"]
    idimp = "SYNC-APP-" + dt.datetime.now().strftime("%Y%m%d%H%M%S")
    contas = {a["id"]: a for a in d.get("accounts", [])}
    cartoes = {c["id"]: c for c in d.get("cards", [])}
    pagas = {(p["cardId"], p["monthKey"]) for p in d.get("invoicePayments", [])}
    fix_pag = {p.get("transactionId"): p for p in d.get("billPayments", []) if p.get("transactionId")}
    rel = dict(idimp=idimp, novos=0, duplicados=0, ignorados_origem_central=0, receitas=0, despesas=0,
               cartoes_novos=0, fixas_novas=0, reserva=0, pendentes=0, saldos_contas={}, divergencias=[])

    # cartões
    cad = {c["nome"] for c in P.ler_tabela(wb, "car")}
    for c in cartoes.values():
        if c["name"] not in cad:
            P.inserir(wb, "car", dict(nome=c["name"], centro="Pessoal", limite=num(c.get("limiteTotal")) or None,
                                      fech=c.get("diaFechamento"), venc=c.get("diaVencimento")))
            cad.add(c["name"])
            rel["cartoes_novos"] += 1
    # contas fixas
    fixas_exist = {f["id"] for f in P.ler_tabela(wb, "fix")}
    for b in d.get("fixedBills", []):
        fid = f"APPFX-{b['id']}"
        if fid in fixas_exist or str(b.get("extId") or "").startswith("CFIN-"):
            continue
        centro = ESCOPO_CENTRO.get(b.get("scope"), "Pessoal")
        P.inserir(wb, "fix", dict(id=fid, desc=b.get("name"), centro=centro,
                                  cat=MAPA_CAT_APP.get((b.get("scope"), b.get("category")), C.PENDENTE),
                                  valor=num(b.get("amount")), dia=b.get("dueDay"),
                                  forma=METODO_FORMA.get(b.get("method"), None),
                                  ativa="N" if b.get("active") is False else "S",
                                  obs="Importada do app Caixa da Carol"))
        rel["fixas_novas"] += 1
    bills = {b["id"]: b for b in d.get("fixedBills", [])}

    def vinc_fixa(t):
        pg = fix_pag.get(t.get("id"))
        if not pg:
            return None
        b = bills.get(pg["billId"], {})
        ext = str(b.get("extId") or "")
        return ext[5:] if ext.startswith("CFIN-") else f"APPFX-{pg['billId']}"

    # lançamentos
    ids, _ = indice_despesas(wb)
    rec_ids = {r["id"] for r in P.ler_tabela(wb, "rec")}
    for t in d.get("transactions", []):
        if str(t.get("extId") or "").startswith("CFIN-"):
            rel["ignorados_origem_central"] += 1
            continue
        tid = f"APP-{t.get('uid') or t['id']}"
        if tid in ids or tid in rec_ids:
            rel["duplicados"] += 1
            continue
        data = data_br(t.get("date"))
        valor = num(t.get("amount"))
        escopo = t.get("scope") or "pessoal"
        centro = ESCOPO_CENTRO.get(escopo, "Pessoal")
        conta = contas.get(t.get("accountId"), {}).get("name") or cartoes.get(t.get("cardId"), {}).get("name")
        forma = METODO_FORMA.get(t.get("method"))
        desc = t.get("description") or t.get("category") or ""
        if t.get("type") == "income":
            P.inserir(wb, "rec", dict(id=tid, centro="Escritório" if escopo == "escritorio" else "Pessoal",
                                      tipo="Outros recebimentos" if escopo == "escritorio" else "Outras fontes de renda",
                                      cliente=desc, vcontr=valor, dprev=data, vrec=valor, drec=data, forma=forma,
                                      conta=conta, sitinf="Recebido", origem="App Caixa da Carol", idimp=idimp,
                                      obs=f"Categoria no app: {t.get('category') or '-'} — confirme o tipo de receita."))
            rel["receitas"] += 1
            rel["novos"] += 1
            continue
        cat = SUB_APP.get((escopo, t.get("subcategory"))) or MAPA_CAT_APP.get((escopo, t.get("category")))
        tipo = "Pagamento de fatura" if t.get("isFaturaPgto") else ("Parcela" if (t.get("parcelaTotal") or 1) > 1 else "Compra")
        if not cat:
            cat = "Cartões de crédito" if t.get("isFaturaPgto") else C.PENDENTE
        mesfat = venc = None
        status = "Pago"
        if t.get("method") == "credito" and t.get("cardId"):
            card = cartoes.get(t["cardId"], {})
            if t.get("invoiceMonth"):
                fech = mes_str(t["invoiceMonth"])
                mesfat = add_meses(fech, 1)          # app: chave = mês do fechamento
                dia = int(num(card.get("diaVencimento")) or 5)
                venc = dt.date(mesfat.year, mesfat.month, min(dia, 28))
            status = "Pago" if (t["cardId"], t.get("invoiceMonth")) in pagas else "Pendente"
        elif data and data > dt.date.today():
            status = "Pendente"
        pt = t.get("parcelaTotal") or 1
        reg = dict(id=tid, data=data, desc=desc, cat=cat, sub=t.get("subcategory"), tipo=tipo,
                   forma=forma, conta=conta, parc=f"{t.get('parcelaNum')}/{pt}" if pt > 1 else None,
                   vtotal=valor, venc=venc or data, status=status, mesfat=mesfat,
                   grupo=f"APPC-{t['purchaseId']}" if t.get("purchaseId") and pt > 1 else None,
                   vinc=vinc_fixa(t),
                   classif="Confirmada" if cat != C.PENDENTE else "PENDENTE",
                   origem="App Caixa da Carol", idimp=idimp,
                   obs=None if cat != C.PENDENTE else f"Categoria no app: {t.get('category')}/{t.get('subcategory') or '-'}")
        P.inserir(wb, C.ABA_CENTRO[centro], reg)
        rel["despesas"] += 1
        rel["novos"] += 1
        if cat == C.PENDENTE:
            rel["pendentes"] += 1
    # reserva de emergência do app
    inv_ids = {r["id"] for r in P.ler_tabela(wb, "invmov")}
    for m in d.get("reserveMovements", []):
        mid = f"APPRS-{m['id']}"
        if mid in inv_ids or str(m.get("extId") or "").startswith("CFIN-"):
            continue
        P.inserir(wb, "invmov", dict(id=mid, data=data_br(m.get("date")),
                                     tipo="Resgate" if m.get("type") in ("retirada", "resgate", "saque") else "Aporte",
                                     classe="Reserva de emergência", produto="Reserva (app)", valor=num(m.get("amount")),
                                     obs=(m.get("note") or "") + " — registrado no app; confirme se houve aplicação efetiva."))
        rel["reserva"] += 1
    # saldos das contas (consulta)
    for a in contas.values():
        s = num(a.get("saldoInicial"))
        for t in d.get("transactions", []):
            if t.get("accountId") == a["id"]:
                s += num(t["amount"]) if t.get("type") == "income" else -num(t["amount"])
        rel["saldos_contas"][a["name"]] = round(s, 2)
    registrar_importacao(wb, id=idimp, arquivo=backup.get("_arquivo"), tipo="Sincronização app → central",
                         origem="App Caixa da Carol", periodo=backup.get("exportadoEm", "")[:10],
                         lidos=len(d.get("transactions", [])), **{"import": rel["novos"]},
                         dups=rel["duplicados"], pend=rel["pendentes"], hash=backup.get("_hash"),
                         status="Concluída", obs=f"cartões novos {rel['cartoes_novos']}, fixas novas {rel['fixas_novas']}, "
                                                 f"reserva {rel['reserva']}, ignorados (vieram da central) {rel['ignorados_origem_central']}")
    return rel


# ---------------------------------------------------------------------------
# Sistema de gestão do escritório (contas a receber) -> central
# Campos conforme o modelo Receivable visto em financeiro.ts:
#   id, description, amount, dueDate, status (PENDENTE/PARCIAL/PAGO),
#   paidAmount, paidAt, paymentMethod, revenueType, clientId/cliente, processId
# ---------------------------------------------------------------------------
TIPO_ESC = {"CONTRATUAL": "Honorários contratuais", "EXITO": "Honorários de êxito",
            "ÊXITO": "Honorários de êxito", "SUCUMBENCIA": "Honorários de sucumbência",
            "SUCUMBÊNCIA": "Honorários de sucumbência", "CONSULTA": "Consultas", "ACORDO": "Acordos",
            "PARCELAMENTO": "Parcelamentos recebidos"}


def importar_escritorio(wb, itens: list[dict], arquivo=None, aplicar_atualizacoes=False) -> dict:
    idimp = "SYNC-ESC-" + dt.datetime.now().strftime("%Y%m%d%H%M%S")
    exist = {r["id"]: r for r in P.ler_tabela(wb, "rec")}
    rel = dict(idimp=idimp, novos=0, atualizados=0, divergencias=[], lidos=len(itens))
    for it in itens:
        g = lambda *ks: next((it[k] for k in ks if it.get(k) not in (None, "")), None)
        rid = f"ESC-{g('id')}"
        valor = valor_br(g("amount", "valor"))
        pago = valor_br(g("paidAmount", "valorPago") or 0)
        status = str(g("status") or "").upper()
        reg = dict(id=rid, centro="Escritório",
                   tipo=TIPO_ESC.get(str(g("revenueType", "tipo") or "").upper(), "Outros recebimentos"),
                   cliente=g("clientName", "cliente", "client", "clientId"), proc=g("processNumber", "processo", "processId", "contractId"),
                   vcontr=valor, dprev=data_br(g("dueDate", "vencimento")),
                   vrec=pago or None, drec=data_br(g("paidAt", "dataPagamento")) if pago else None,
                   forma=g("paymentMethod", "formaPagamento"), sitinf="Recebido" if status == "PAGO" else ("Cancelado" if status == "CANCELADO" else None),
                   origem="Sistema do escritório", idimp=idimp, obs=g("description", "descricao"))
        if rid not in exist:
            P.inserir(wb, "rec", reg)
            rel["novos"] += 1
            continue
        atual = exist[rid]
        patch = {k: reg[k] for k in ("vrec", "drec", "sitinf", "vcontr", "dprev")
                 if reg[k] not in (None, "") and atual.get(k) != reg[k]}
        if not patch:
            continue
        if aplicar_atualizacoes:
            P.atualizar(wb, "rec", atual["_row"], patch, "Sincronização com o sistema do escritório", idimp=idimp)
            rel["atualizados"] += 1
        else:
            rel["divergencias"].append(dict(id=rid, campos=patch))
    registrar_importacao(wb, id=idimp, arquivo=arquivo, tipo="Sistema do escritório", origem="Contas a receber",
                         lidos=rel["lidos"], **{"import": rel["novos"]}, dups=0, status="Concluída",
                         obs=f"{rel['atualizados']} atualizados; {len(rel['divergencias'])} divergência(s) aguardando autorização")
    return rel


def ler_itens_escritorio(path: Path) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        dados = json.loads(p.read_text(encoding="utf-8"))
        return dados if isinstance(dados, list) else dados.get("receivables") or dados.get("itens") or []
    txt = p.read_bytes().decode("utf-8-sig", errors="ignore")
    dial = csv.Sniffer().sniff(txt[:2048], delimiters=";,\t")
    return list(csv.DictReader(io.StringIO(txt), dialect=dial))
