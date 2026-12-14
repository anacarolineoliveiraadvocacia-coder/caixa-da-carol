#!/usr/bin/env python3
"""Central Financeira 2027 — linha de comando do agente financeiro.

Uso (a partir da pasta do projeto):
    python3 central/central.py <comando> [opções]

Comandos principais:
    iniciar                     cria a planilha de trabalho em central/dados/
    diagnostico                 lista o que falta para o diagnóstico
    resumo [--mes AAAA-MM]      quanto entrou, saiu, falta, está comprometido
    calendario                  compromissos futuros mês a mês
    projecao                    30/60/90/180 dias (diária)
    posso-comprar VALOR         VERDE/AMARELO/VERMELHO
    dividas                     prioridade de quitação e origem das dívidas
    giro                        capital de giro e retirada sustentável
    regras                      Regra 1 (dízimo 18%) e Regra 2 (primícias ÷30)
    fechamento --mes AAAA-MM    relatório mensal completo (Markdown)
    pendencias                  lançamentos aguardando classificação
    importar-fatura ARQ         fatura PDF/CSV/OFX/JSON (lote)
    importar-extrato ARQ        extrato OFX/CSV/JSON (conciliação)
    importar-app BACKUP.json    backup do app Caixa da Carol -> central
    importar-escritorio ARQ     contas a receber do sistema do escritório
    exportar-app                central -> pacote para importar no app
    classificar ID ...          confirma/corrige a classificação de um lançamento
    refinanciar ID ...          liquida a dívida antiga e cria a nova
    gerar-modelo                regenera o modelo vazio (não toca nos dados)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cfin import config as C  # noqa: E402
from cfin import importadores as I  # noqa: E402
from cfin import motor as M  # noqa: E402
from cfin import planilha as P  # noqa: E402
from cfin import relatorios as R  # noqa: E402
from cfin.motor import brl  # noqa: E402


def _data(s):
    return I.data_br(s) if s else None


def _carregar(a):
    wb = P.abrir(Path(a.planilha))
    return wb, M.carregar(wb, _data(a.data_ref))


def cmd_iniciar(a):
    p = Path(a.planilha)
    if p.exists():
        print(f"Já existe: {p} (nada foi sobrescrito).")
        return
    P.abrir(p)
    print(f"Planilha de trabalho criada: {p}")


def cmd_gerar_modelo(a):
    print("Modelo gerado:", P.gerar(C.MODELO))


def cmd_diagnostico(a):
    _, d = _carregar(a)
    falta = M.diagnostico(d)
    print("DIAGNÓSTICO — informações ainda necessárias:\n")
    for i, f in enumerate(falta, 1):
        print(f"{i:2}. {f}")
    if not falta:
        print("Nada pendente. Pode construir o orçamento-base (fechamento de dez/2026).")


def cmd_resumo(a):
    _, d = _carregar(a)
    print(R.texto_resumo(d, I.mes_str(a.mes), a.saldo_atual))


def cmd_calendario(a):
    _, d = _carregar(a)
    print(R.texto_calendario(d, so_futuro=not a.tudo))


def cmd_projecao(a):
    _, d = _carregar(a)
    for p in M.projecao(d, saldo_atual=a.saldo_atual, ponderar=a.ponderar):
        print(f"{p['dias']:>3} dias (até {p['ate']:%d/%m/%Y}): entradas {brl(p['entradas'])} | saídas {brl(p['saidas'])} | "
              f"saldo final {brl(p['saldo_final']) if p['saldo_final'] is not None else 'informe o saldo'} | "
              f"menor saldo {brl(p['menor_saldo']) if p['menor_saldo'] is not None else '—'}"
              + (" 🔴 NEGATIVO" if p["negativo"] else ""))
    if a.eventos:
        print("\nEventos (próximos 30 dias):")
        for data, v, desc in M.eventos_futuros(d, d.ref + dt.timedelta(days=30)):
            print(f"  {data:%d/%m}  {brl(v):>14}  {desc}")


def cmd_posso_comprar(a):
    _, d = _carregar(a)
    r = M.avaliar_compra(d, a.valor, a.parcelas, a.centro, a.essencial, I.mes_str(a.inicio),
                         a.saldo_atual, a.descricao or "a compra")
    print(f"\n[{r['cor']}] {r['recomendacao']}\n")
    print(r["texto"], "\n")
    for m in r["motivos_vermelho"]:
        print("  🔴", m)
    for m in r["motivos_amarelo"]:
        print("  🟡", m)
    print("\n  Mês       saldo sem a compra   saldo com a compra")
    for (m, s1), (_, s2) in zip(r["saldo_sem"], r["saldo_com"]):
        print(f"  {m:%m/%Y}  {brl(s1):>18}  {brl(s2):>18}")
    print("\n(Limite de cartão não é considerado renda.)")


def cmd_dividas(a):
    _, d = _carregar(a)
    e = M.endividamento(d)
    print(f"Faturas abertas {brl(e['faturas_abertas'])} | parcelas futuras {brl(e['parcelas_futuras'])} | "
          f"dívidas {brl(e['dividas'])} | TOTAL {brl(e['total'])} | juros/mês {brl(e['juros_mes'])}\n")
    for x in M.dividas_prioridade(d):
        print(f"{x['prioridade']}. {x['credor']} ({x['tipo']}) taxa {x['taxa_am']:.2%} a.m. "
              f"({(x['taxa_aa'] or 0):.1%} a.a.) saldo {brl(x['saldo'])} juros/mês {brl(x['juros_mes'])}"
              + (" ⚠ CARA" if x["cara"] else ""))
    org = M.origem_endividamento(d)
    if org:
        print("\nOrigem:", "; ".join(f"{k}: {brl(v)}" for k, v in org.items()))


def cmd_giro(a):
    _, d = _carregar(a)
    g = M.capital_giro(d)
    if not g["dados_suficientes"]:
        print("⚠ Menos de 3 meses fechados com dados do escritório: médias ainda não confiáveis.\n")
    for k in ("media_recebimentos", "desvio", "media_operacional", "honorarios_pendentes", "inadimplente",
              "fixas_escritorio", "caixa_pj", "conservador", "reforco_mensal", "retirada_sustentavel"):
        print(f"{k:24} {brl(g[k])}")
    print(f"{'variação (CV)':24} {g['cv']:.0%}" if g["cv"] is not None else "variação (CV)            —")
    for n, c in g["cenarios"].items():
        print(f"Reserva {n} meses: meta {brl(c['meta'])} · falta {brl(c['falta'])}")


def cmd_regras(a):
    _, d = _carregar(a)
    print("REGRA 1 — DÍZIMO 18%")
    for x in M.regra18(d):
        if x["base"] or x["investido"]:
            print(f"  {x['mes']:%m/%Y} recebido {brl(x['total'])} base {brl(x['base'])} destinado {brl(x['destinado'])} "
                  f"investido {brl(x['investido'])} | acumulado a investir {brl(x['disponivel'])}")
    print("REGRA 2 — PRIMÍCIAS (÷ divisor)")
    for x in M.premiacoes(d):
        if x["base"]:
            print(f"  {x['mes']:%m/%Y} base {brl(x['base'])} referência {brl(x['referencia'])} (aguarda confirmação)")


def cmd_fechamento(a):
    _, d = _carregar(a)
    mes = I.mes_str(a.mes) or M.add_meses(d.mes_ref, -1)
    txt = R.fechamento(d, mes)
    out = C.DADOS / "relatorios" / f"fechamento-{mes:%Y-%m}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(txt, encoding="utf-8")
    print(txt)
    print(f"\n(salvo em {out})")


def cmd_pendencias(a):
    _, d = _carregar(a)
    n = 0
    for r in d.despesas:
        if r["cat"] == C.PENDENTE or r["classif"] in ("PENDENTE", "Sugerida"):
            n += 1
            print(f"{r['id']:<18} {r['data'] or '':%d/%m/%Y} {brl(r['valor']):>12}  [{r['centro']} · {r['cat']}] "
                  f"{r['desc']}  {('— ' + r['obs']) if r['obs'] else ''}")
    for r in d.receitas:
        if r["obs"] and "confirme" in str(r["obs"]).lower():
            n += 1
            print(f"{r['id']:<18} receita {brl(r['vrec_n'] or r['vprev']):>12}  [{r['tipo']}] {r['cliente']} — {r['obs']}")
    print(f"\n{n} item(ns) aguardando confirmação.")


def _salvar(wb, a):
    p = P.salvar(wb, Path(a.planilha))
    print(f"\nPlanilha atualizada: {p}")


def _imprimir_rel_fatura(rel):
    print(f"\nFATURA {rel['cartao']} — vencimento {rel['mes_fatura']:%m/%Y}  (importação {rel['idimp']})")
    print(f"Lidos {rel['lidos']} | importados {rel['importados']} | já existentes {rel['duplicados']} | "
          f"possíveis duplicidades {rel['possiveis_dup']} | pendentes {rel['pendentes']}")
    print("\n| Categoria | Valor |\n|---|---|")
    for k, v in sorted(rel["por_categoria"].items(), key=lambda kv: -kv[1]):
        print(f"| {k} | {brl(v)} |")
    print(f"| **Total lançado** | **{brl(rel['total'])}** |")
    if rel.get("total_informado") not in (None, ""):
        dif = round(float(rel["total_informado"]) - rel["total"], 2)
        print(f"\nTotal informado na fatura {brl(float(rel['total_informado']))} · diferença {brl(dif)}"
              + ("  ⚠ conferir (pagamentos/créditos anteriores ou lançamento faltando)" if abs(dif) > 0.01 else "  ✓"))
    print(f"\nCustos financeiros (juros/IOF/encargos/tarifas): {brl(rel['custos_financeiros'])}")
    if rel["novos_parcelamentos"]:
        print("Parcelamentos novos (compromissos futuros):")
        for p in rel["novos_parcelamentos"]:
            print(f"  {p['desc']}: {p['n']}x {brl(p['vparc_in'])} (1ª em {p['mes1']:%m/%Y})")
    if rel["sugestoes"]:
        print("\nClassificações para você confirmar:")
        for s in rel["sugestoes"]:
            print(f"  {s['id']} {s['data'] or ''} {s['desc']} {brl(s['valor'])} → {s['centro']} · {s['categoria']}"
                  + (f"  ({s['aviso']})" if s.get("aviso") else ""))


def cmd_importar_fatura(a):
    arq = Path(a.arquivo)
    wb, _ = _carregar(a)
    hsh = I.hash_arquivo(arq)
    ja = I.ja_importado(wb, hsh)
    if ja and not a.forcar:
        print(f"Este arquivo já foi importado em {ja['quando']} ({ja['id']}). Use --forcar para reprocessar "
              "(lançamentos já existentes continuam sendo ignorados).")
        return
    suf = arq.suffix.lower()
    if suf == ".json":
        lote = json.loads(arq.read_text(encoding="utf-8"))
    else:
        if not a.cartao or not a.mes_fatura:
            sys.exit("Informe --cartao e --mes-fatura AAAA-MM (mês do vencimento).")
        if suf == ".ofx":
            lanc = I.ler_ofx(arq)
            for l in lanc:
                l["valor"] = -l["valor"]   # OFX de cartão: débito vem negativo
        elif suf in (".csv", ".txt"):
            lanc = I.ler_csv(arq)
            if a.inverter_sinal:
                for l in lanc:
                    l["valor"] = -l["valor"]
        elif suf == ".pdf":
            ano = I.mes_str(a.mes_fatura).year
            lanc, texto = I.ler_pdf(arq, ano)
            rasc = C.DADOS / "lotes" / f"{arq.stem}.lote.json"
            lote = dict(formato="cfin-lote", tipo="fatura", arquivo=arq.name, cartao=a.cartao,
                        mes_fatura=a.mes_fatura, vencimento=a.vencimento, total_fatura=a.total,
                        centro_padrao=a.centro_padrao, hash=hsh, lancamentos=lanc)
            R.salvar_json(lote, rasc)
            (C.DADOS / "lotes" / f"{arq.stem}.txt").write_text(texto, encoding="utf-8")
            print(f"PDF lido de forma heurística: {len(lanc)} linha(s) com data/valor encontradas.\n"
                  f"Rascunho do lote: {rasc}\nTexto completo: {C.DADOS / 'lotes' / (arq.stem + '.txt')}\n"
                  "Revise o rascunho (o agente compara com o texto e completa o que faltar) e importe com:\n"
                  f"  python3 central/central.py importar-fatura {rasc}")
            return
        else:
            sys.exit("Formato não suportado. Use PDF, CSV, OFX ou um lote JSON.")
        lote = dict(formato="cfin-lote", tipo="fatura", arquivo=arq.name, cartao=a.cartao,
                    mes_fatura=a.mes_fatura, vencimento=a.vencimento, total_fatura=a.total,
                    centro_padrao=a.centro_padrao, lancamentos=lanc)
    lote["hash"] = lote.get("hash") or hsh
    lote.setdefault("arquivo", arq.name)
    rel = I.importar_lote_fatura(wb, lote)
    _imprimir_rel_fatura(rel)
    _salvar(wb, a)


def cmd_importar_extrato(a):
    arq = Path(a.arquivo)
    wb, _ = _carregar(a)
    hsh = I.hash_arquivo(arq)
    ja = I.ja_importado(wb, hsh)
    if ja and not a.forcar:
        print(f"Este arquivo já foi importado em {ja['quando']} ({ja['id']}).")
        return
    suf = arq.suffix.lower()
    if suf == ".json":
        lote = json.loads(arq.read_text(encoding="utf-8"))
    else:
        if not a.conta:
            sys.exit("Informe --conta NOME.")
        lanc = I.ler_ofx(arq) if suf == ".ofx" else I.ler_csv(arq)
        lote = dict(formato="cfin-lote", tipo="extrato", arquivo=arq.name, conta=a.conta,
                    centro_padrao=a.centro_padrao, lancamentos=lanc)
    lote["hash"] = hsh
    rel = I.importar_lote_extrato(wb, lote)
    print(json.dumps({k: v for k, v in rel.items()}, ensure_ascii=False, indent=2, default=str))
    _salvar(wb, a)


def cmd_importar_app(a):
    arq = Path(a.arquivo)
    wb, _ = _carregar(a)
    bk = json.loads(arq.read_text(encoding="utf-8"))
    bk["_arquivo"], bk["_hash"] = arq.name, I.hash_arquivo(arq)
    rel = I.importar_backup_app(wb, bk)
    print(json.dumps(rel, ensure_ascii=False, indent=2, default=str))
    _salvar(wb, a)


def cmd_importar_escritorio(a):
    wb, _ = _carregar(a)
    itens = I.ler_itens_escritorio(Path(a.arquivo))
    rel = I.importar_escritorio(wb, itens, Path(a.arquivo).name, a.aplicar_atualizacoes)
    print(json.dumps(rel, ensure_ascii=False, indent=2, default=str))
    if rel["divergencias"] and not a.aplicar_atualizacoes:
        print("\nHá divergências com registros já existentes. Nada foi sobrescrito. "
              "Após sua autorização, rode de novo com --aplicar-atualizacoes.")
    _salvar(wb, a)


def cmd_exportar_app(a):
    wb, d = _carregar(a)
    pac = R.pacote_para_app(d, _data(a.desde))
    out = C.DADOS / "exportacoes" / f"central-para-app-{dt.date.today():%Y-%m-%d}.json"
    R.salvar_json(pac, out)
    I.registrar_importacao(wb, id="SYNC-OUT-" + dt.datetime.now().strftime("%Y%m%d%H%M%S"), arquivo=out.name,
                           tipo="Sincronização central → app", origem="Central", lidos=len(pac["lancamentos"]),
                           **{"import": len(pac["lancamentos"])}, status="Gerado",
                           obs="Importar no app: Mais → Ajustes → Central Financeira → Importar pacote")
    _salvar(wb, a)
    print(f"Pacote gerado: {out}\n{len(pac['lancamentos'])} lançamento(s), {len(pac['cartoes'])} cartão(ões), "
          f"{len(pac['contasFixas'])} conta(s) fixa(s), {len(pac['reserva'])} movimento(s) de reserva.")


def cmd_classificar(a):
    wb, d = _carregar(a)
    alvo = next((r for r in d.despesas if r["id"] == a.id), None)
    if not alvo:
        sys.exit("ID não encontrado nas abas de despesas.")
    tk = C.ABA_CENTRO[alvo["centro"]]
    novo_centro = a.centro or alvo["centro"]
    if a.categoria and a.categoria not in C.CATEGORIAS[novo_centro]:
        sys.exit(f"Categoria inválida para {novo_centro}. Opções: {', '.join(C.CATEGORIAS[novo_centro])}")
    if novo_centro == alvo["centro"]:
        patch = {"classif": "Confirmada"}
        if a.categoria:
            patch["cat"] = a.categoria
        if a.origem_divida:
            patch["origdiv"] = a.origem_divida
        P.atualizar(wb, tk, alvo["_row"], patch, a.motivo or "Classificação confirmada pela Carol", autor="Carol")
    else:
        # muda de centro sem apagar: zera o % no centro antigo e cria a linha no novo
        P.atualizar(wb, tk, alvo["_row"], {"rateio": 0, "obs": f"Transferido para {novo_centro} (ver {a.id}-{novo_centro[:3].upper()})"},
                    a.motivo or "Reclassificação de centro de custo", autor="Carol")
        novo = {k: v for k, v in alvo.items() if k in [c[0] for c in C.COLS_DESPESA]}
        novo.update(id=f"{a.id}-{novo_centro[:3].upper()}", cat=a.categoria or C.PENDENTE, classif="Confirmada",
                    rateio=None, grupo=alvo["grupo"] or a.id, origdiv=a.origem_divida or alvo["origdiv"])
        P.inserir(wb, C.ABA_CENTRO[novo_centro], novo)
        P.registrar_log(wb, "Carol", C.ABAS[C.ABA_CENTRO[novo_centro]], novo["id"], "Inclusão", "linha", None,
                        "reclassificada", f"Veio de {alvo['centro']}")
    _salvar(wb, a)


def cmd_refinanciar(a):
    wb, d = _carregar(a)
    velha = next((v for v in d.dividas if v["id"] == a.id), None)
    if not velha:
        sys.exit("Dívida não encontrada na aba 08.")
    novo_id = a.novo_id or f"DIV-{I.h(a.id, dt.datetime.now(), n=6)}"
    P.atualizar(wb, "div", velha["_row"], {"status": "Refinanciada", "substpor": novo_id},
                "Refinanciamento: obrigação anterior liquidada", autor="Carol")
    P.inserir(wb, "div", dict(id=novo_id, credor=a.credor or velha["credor"], tipo="Refinanciamento",
                              centro=velha["centro"], origem=velha["origem"], final=f"Refinancia {a.id}",
                              data=_data(a.data) or dt.date.today(), vorig=a.valor, taxa=a.taxa, n=a.parcelas,
                              vparc=a.valor_parcela, mes1=I.mes_str(a.mes1), pagas=0, status="Ativa", subst=a.id,
                              viacartao=a.via_cartao))
    P.registrar_log(wb, "Carol", C.ABAS["div"], novo_id, "Refinanciamento", "nova dívida", None, novo_id,
                    f"Substitui {a.id}")
    custo_novo = (a.valor_parcela or 0) * (a.parcelas or 0)
    print(f"{a.id} marcada como Refinanciada; nova dívida {novo_id}. "
          f"Custo total da nova: {brl(custo_novo)} (juros {brl(custo_novo - (a.valor or 0))}).")
    _salvar(wb, a)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--planilha", default=str(C.PLANILHA))
    ap.add_argument("--data-ref", help="data de referência (AAAA-MM-DD); padrão: hoje")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def add(nome, fn, **kw):
        p = sp.add_parser(nome, **kw)
        p.set_defaults(fn=fn)
        return p

    add("iniciar", cmd_iniciar)
    add("gerar-modelo", cmd_gerar_modelo)
    add("diagnostico", cmd_diagnostico)
    p = add("resumo", cmd_resumo)
    p.add_argument("--mes")
    p.add_argument("--saldo-atual", type=float)
    p = add("calendario", cmd_calendario)
    p.add_argument("--tudo", action="store_true")
    p = add("projecao", cmd_projecao)
    p.add_argument("--saldo-atual", type=float, help="saldo real somado de todas as contas hoje")
    p.add_argument("--ponderar", action="store_true", help="pondera recebimentos pela probabilidade")
    p.add_argument("--eventos", action="store_true")
    p = add("posso-comprar", cmd_posso_comprar)
    p.add_argument("valor", type=float)
    p.add_argument("--parcelas", type=int, default=1)
    p.add_argument("--centro", default="Pessoal", choices=C.CENTROS)
    p.add_argument("--essencial", action="store_true")
    p.add_argument("--inicio", help="mês da 1ª parcela (AAAA-MM)")
    p.add_argument("--saldo-atual", type=float)
    p.add_argument("--descricao")
    add("dividas", cmd_dividas)
    add("giro", cmd_giro)
    add("regras", cmd_regras)
    p = add("fechamento", cmd_fechamento)
    p.add_argument("--mes")
    add("pendencias", cmd_pendencias)
    p = add("importar-fatura", cmd_importar_fatura)
    p.add_argument("arquivo")
    p.add_argument("--cartao")
    p.add_argument("--mes-fatura", help="mês do VENCIMENTO (AAAA-MM)")
    p.add_argument("--vencimento")
    p.add_argument("--total", type=float)
    p.add_argument("--centro-padrao", default="Pessoal", choices=C.CENTROS)
    p.add_argument("--inverter-sinal", action="store_true", help="CSV com gastos negativos")
    p.add_argument("--forcar", action="store_true")
    p = add("importar-extrato", cmd_importar_extrato)
    p.add_argument("arquivo")
    p.add_argument("--conta")
    p.add_argument("--centro-padrao", default="Pessoal", choices=C.CENTROS)
    p.add_argument("--forcar", action="store_true")
    p = add("importar-app", cmd_importar_app)
    p.add_argument("arquivo")
    p = add("importar-escritorio", cmd_importar_escritorio)
    p.add_argument("arquivo")
    p.add_argument("--aplicar-atualizacoes", action="store_true")
    p = add("exportar-app", cmd_exportar_app)
    p.add_argument("--desde")
    p = add("classificar", cmd_classificar)
    p.add_argument("id")
    p.add_argument("--categoria")
    p.add_argument("--centro", choices=C.CENTROS)
    p.add_argument("--origem-divida", choices=C.ORIGENS_DIVIDA)
    p.add_argument("--motivo")
    p = add("refinanciar", cmd_refinanciar)
    p.add_argument("id")
    p.add_argument("--novo-id")
    p.add_argument("--credor")
    p.add_argument("--valor", type=float, required=True, help="valor refinanciado")
    p.add_argument("--taxa", type=float, help="taxa ao mês em decimal (0.0499 = 4,99%)")
    p.add_argument("--parcelas", type=int, required=True)
    p.add_argument("--valor-parcela", type=float, required=True)
    p.add_argument("--mes1", required=True, help="mês da 1ª parcela AAAA-MM")
    p.add_argument("--data")
    p.add_argument("--via-cartao", help="nome do cartão, se a parcela vem na fatura")
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
