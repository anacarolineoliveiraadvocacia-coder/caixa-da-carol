"""Configuração central: categorias, listas padronizadas, parâmetros e
estrutura (colunas) de cada aba da CENTRAL_FINANCEIRA_2027.xlsx.

Este arquivo é a ÚNICA fonte de verdade da estrutura. O gerador da planilha,
o motor de cálculo e os importadores leem daqui — assim as colunas nunca
ficam fora de sincronia.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent          # .../central
DADOS = RAIZ / "dados"                                  # NÃO versionado (dados reais)
MODELO = RAIZ / "CENTRAL_FINANCEIRA_2027.xlsx"          # modelo vazio (versionado)
PLANILHA = DADOS / "CENTRAL_FINANCEIRA_2027.xlsx"       # cópia de trabalho com dados reais

PENDENTE = "PENDENTE DE CLASSIFICAÇÃO"

# Meses cobertos pelos quadros mensais: diagnóstico (dez/2026) + execução 2027
# + 6 meses de 2028 (para a projeção de 180 dias a partir do fim do ano).
MES_INICIAL = dt.date(2026, 12, 1)
N_MESES = 19  # dez/2026 .. jun/2028


def meses_quadro() -> list[dt.date]:
    out, y, m = [], MES_INICIAL.year, MES_INICIAL.month
    for _ in range(N_MESES):
        out.append(dt.date(y, m, 1))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


# ---------------------------------------------------------------------------
# Centros de custo e categorias
# ---------------------------------------------------------------------------
CENTROS = ["Pessoal", "Filho", "Escritório"]

CATEGORIAS = {
    "Pessoal": [
        "Moradia", "Alimentação", "Supermercado", "Energia", "Água", "Internet",
        "Telefone", "Plano de saúde", "Academia", "Beleza e cuidados pessoais",
        "Cabelo", "Vestuário", "Transporte", "Combustível", "Lazer",
        "Restaurantes", "Compras pessoais", "Ofertas e contribuições",
        "Dízimo (18%)", "Primícias (÷30)",
        "Despesas familiares (mãe/família)", "Saúde (farmácia/consultas)",
        "Despesas bancárias", "Cartões de crédito", "Empréstimos", "Juros",
        "Parcelamentos", "Investimentos", "Reserva de emergência",
        "Outras despesas", PENDENTE,
    ],
    "Filho": [
        "Alimentação", "Fraldas e higiene", "Vestuário", "Plano de saúde",
        "Cuidadora / babá",
        "Medicamentos", "Consultas", "Escola e educação", "Brinquedos", "Lazer",
        "Transporte", "Festas e comemorações", "Despesas extraordinárias",
        PENDENTE,
    ],
    "Escritório": [
        "Anúncios e tráfego pago", "Meta Ads", "Google Ads", "Softwares jurídicos",
        "Sistemas de gestão", "Assinaturas", "Honorários de colaboradores",
        "Prestadores de serviços", "Contabilidade", "Internet e telefone",
        "Equipamentos", "Material de escritório", "Custas processuais",
        "Despesas administrativas", "Marketing", "Cursos e capacitação",
        "Impostos", "Tarifas bancárias", "Juros e encargos financeiros",
        "Parcelamentos", "Investimentos no escritório", "Pró-labore",
        "Outras despesas", PENDENTE,
    ],
}

# Categorias que NÃO são despesa operacional do escritório
CAT_ESC_NAO_OPERACIONAL = {"Pró-labore", "Investimentos no escritório"}
CAT_ESC_ANUNCIOS = ["Meta Ads", "Google Ads", "Anúncios e tráfego pago", "Marketing"]
CAT_ESC_SOFTWARE = ["Softwares jurídicos", "Sistemas de gestão", "Assinaturas"]

# Tipo do lançamento: separa consumo de custo financeiro e de liquidações.
TIPOS_LANCAMENTO = [
    "Compra", "Parcela", "Conta fixa", "Juros", "IOF", "Multa", "Encargos",
    "Tarifa", "Anuidade", "Parcelamento de fatura", "Empréstimo",
    "Refinanciamento", "Estorno", "Pagamento de fatura", "Transferência interna",
    "Outro",
]
TIPOS_CUSTO_FINANCEIRO = ["Juros", "IOF", "Multa", "Encargos", "Tarifa", "Anuidade"]
TIPOS_DIVIDA = ["Parcelamento de fatura", "Empréstimo", "Refinanciamento"]
# Tipos que nunca entram em somas de gasto (são liquidação/transferência):
TIPOS_EXCLUIDOS = ["Pagamento de fatura", "Transferência interna"]

NATUREZAS = ["Fixa", "Variável", "Extraordinária"]
FORMAS_PAGAMENTO = ["Pix", "Débito", "Crédito", "Dinheiro", "Boleto",
                    "Transferência", "Débito automático"]
STATUS_DESPESA = ["Pago", "Pendente"]
ORIGENS_DIVIDA = [
    "Consumo", "Cobertura de atraso de recebimentos", "Despesa essencial",
    "Investimento no escritório", "Emergência", "Misto", "Não se aplica",
]
CLASSIFICACAO = ["Confirmada", "Sugerida", "PENDENTE"]
ORIGEM_DADO = ["Manual", "Fatura", "Extrato", "App Caixa da Carol",
               "Sistema do escritório", "Lote Claude"]

# Receitas -----------------------------------------------------------------
# (tipo, centro, entra base 18%, entra base premiação, receita externa)
# "Receita externa" = dinheiro que entra de fora. Distribuições do escritório
# para a pessoa física e transferências entre contas próprias são INTERNAS e
# não podem ser somadas de novo no consolidado (evita dupla contagem).
TIPOS_RECEITA = [
    ("Honorários contratuais", "Escritório", "S", "S", "S"),
    ("Honorários de êxito", "Escritório", "S", "S", "S"),
    ("Honorários de sucumbência", "Escritório", "S", "S", "S"),
    ("Consultas", "Escritório", "S", "S", "S"),
    ("Parcelamentos recebidos", "Escritório", "S", "S", "S"),
    ("Acordos", "Escritório", "S", "S", "S"),
    ("Outros recebimentos", "Escritório", "S", "S", "S"),
    ("Transferência recebida (terceiros)", "Pessoal", "S", "S", "S"),
    ("Rendimentos", "Pessoal", "N", "N", "S"),
    ("Outras fontes de renda", "Pessoal", "S", "S", "S"),
    ("Distribuição do escritório (pró-labore/lucros)", "Pessoal", "N", "N", "N"),
    ("Transferência entre contas próprias", "Pessoal", "N", "N", "N"),
    ("Resgate de investimento", "Pessoal", "N", "N", "N"),
]
SITUACOES_RECEITA = ["Previsto", "Recebido", "Atrasado", "Inadimplente", "Cancelado"]
PROBABILIDADES = [("Alta", 0.9), ("Média", 0.6), ("Baixa", 0.3), ("Incerta", 0.0)]

TIPOS_DIVIDA_CAD = [
    "Cartão - rotativo", "Cartão - parcelamento de fatura", "Cartão - empréstimo/saque",
    "Empréstimo pessoal", "Consignado", "Cheque especial", "Financiamento",
    "Refinanciamento", "Acordo/renegociação", "Empréstimo familiar", "Outro",
]
STATUS_DIVIDA = ["Ativa", "Liquidada", "Refinanciada", "Renegociada"]
STATUS_PARCELAMENTO = ["Ativo", "Quitado", "Antecipado", "Refinanciado"]
STATUS_FATURA = ["Aberta", "Paga", "Paga parcialmente", "Parcelada", "Rotativo"]
TIPOS_MOV_INVEST = ["Aporte", "Resgate", "Rendimento"]
CLASSES_INVEST = ["Regra 18%", "Reserva de emergência", "Capital de giro (PJ)",
                  "Objetivo específico", "Outro"]
STATUS_PREMIO = ["Calculada", "Aprovada", "Paga", "Não aplicada"]
SIM_NAO = ["S", "N"]

# ---------------------------------------------------------------------------
# Parâmetros (aba 19). (nome definido, rótulo, valor padrão, formato, nota)
# Valor None = deve ser informado pela Carol (nada é inventado).
# ---------------------------------------------------------------------------
PARAMETROS = [
    ("DATA_REF", "Data de referência das análises", "=TODAY()", "dd/mm/yyyy",
     "Padrão = hoje. Troque por uma data fixa para analisar o passado."),
    ("MES_REF", "Mês de referência (calculado)", "=DATE(YEAR(DATA_REF),MONTH(DATA_REF),1)",
     "mmm/yyyy", "Não editar."),
    ("PCT_INVEST", "Regra 1 — Dízimo: % dos recebimentos", 0.18, "0.0%",
     "Sua regra: 18% dos recebimentos efetivos vão para a Igreja (dízimo)."),
    ("DIV_PREMIO", "Regra 2 — Primícias: divisor", 30, "0",
     "Primícias = total recebido ÷ divisor, separado para a Igreja."),
    ("SALDO_INICIAL", "Saldo consolidado em contas no início do 1º mês (R$)", None,
     "#,##0.00", "Soma dos saldos PF+PJ em 01/12/2026 (extratos)."),
    ("SALDO_CAIXA_PJ", "Saldo atual do caixa do escritório (R$)", None, "#,##0.00",
     "Conta(s) usadas pelo escritório, na data de referência."),
    ("SALDO_RESERVA_INICIAL", "Reserva de emergência já existente (R$)", None,
     "#,##0.00", "Se já houver reserva aplicada antes do sistema."),
    ("MESES_MEDIA", "Meses usados nas médias", 6, "0", "Janela das médias (receita/despesa)."),
    ("META_RESERVA_MESES", "Meta da reserva de emergência (meses de custo pessoal)", None,
     "0", "Definir após o diagnóstico."),
    ("META_GIRO_MESES", "Meta de capital de giro (meses de despesa operacional)", None,
     "0", "Escolher entre os cenários 3, 4 ou 6 da aba 16."),
    ("OFERTA_PCT", "Meta de ofertas e contribuições (% do recebido)", None, "0.0%",
     "Opcional."),
    ("RENTAB_ESPERADA_AM", "Rentabilidade líquida esperada dos investimentos (% a.m.)",
     None, "0.00%", "Para comparar com o custo das dívidas (Regra 5)."),
    ("LIMIAR_TAXA_ALTA_AM", "Taxa a partir da qual a dívida é 'cara' (% a.m.)", 0.03,
     "0.00%", "Dívidas acima disso têm prioridade sobre novos aportes."),
    ("COLCHAO_MINIMO", "Colchão mínimo de caixa para decisões de compra (R$)", None,
     "#,##0.00", "Se vazio, o agente usa 1 mês de despesas fixas."),
]

# ---------------------------------------------------------------------------
# Estrutura das abas de dados.
# Cada coluna: (chave, cabeçalho, largura, tipo, extra)
#   tipo "in"  = entrada de dados
#   tipo "f"   = fórmula; extra = modelo com [chave] -> célula da mesma linha
#   extra p/ "in": dict(lista=<nome da lista de validação>, fmt=<formato>)
# ---------------------------------------------------------------------------
LINHA_CAB = 4      # linha do cabeçalho
LINHA_INI = 5      # primeira linha de dados

ABAS = {
    "dash": "01 - Dashboard Geral",
    "rec": "02 - Receitas",
    "pes": "03 - Despesas Pessoais",
    "fil": "04 - Despesas Filho",
    "esc": "05 - Despesas Escritório",
    "car": "06 - Cartões de Crédito",
    "par": "07 - Parcelamentos",
    "div": "08 - Dívidas e Refinanc.",
    "fix": "09 - Contas Fixas",
    "prev": "10 - Recebimentos Previstos",
    "fluxo": "11 - Fluxo de Caixa",
    "inv": "12 - Investimentos",
    "prem": "13 - Premiações",
    "ofe": "14 - Ofertas e Contribuições",
    "anu": "15 - Anúncios e Marketing",
    "giro": "16 - Capital de Giro",
    "plan": "17 - Planejamento Mensal",
    "proj": "18 - Projeção Financeira",
    "cat": "19 - Categorias",
    "imp": "20 - Histórico Importações",
    "log": "21 - Log de Alterações",
}
ABA_CENTRO = {"Pessoal": "pes", "Filho": "fil", "Escritório": "esc"}

DATA = "dd/mm/yyyy"
MES = "mmm/yy"
BRL = '#,##0.00;[Red]-#,##0.00;"-"'
PCT = "0.0%"

COLS_DESPESA = [
    ("id", "ID", 16, "in", {}),
    ("data", "Data (compra/competência)", 13, "in", {"fmt": DATA}),
    ("mes", "Mês competência", 10, "f",
     '=IF([data]="","",DATE(YEAR([data]),MONTH([data]),1))'),
    ("desc", "Descrição / estabelecimento", 34, "in", {}),
    ("cat", "Categoria", 26, "in", {"lista": "@CATEGORIA"}),
    ("sub", "Subcategoria / detalhe", 18, "in", {}),
    ("tipo", "Tipo do lançamento", 18, "in", {"lista": "L_TIPO_LANC"}),
    ("nat", "Natureza", 13, "in", {"lista": "L_NATUREZA"}),
    ("forma", "Forma de pagamento", 13, "in", {"lista": "L_FORMA"}),
    ("conta", "Conta / cartão", 18, "in", {}),
    ("parc", "Parcela (n/N)", 9, "in", {}),
    ("vtotal", "Valor do lançamento (R$)", 14, "in", {"fmt": BRL}),
    ("rateio", "% deste centro", 9, "in", {"fmt": PCT}),
    ("valor", "Valor no centro (R$)", 14, "f",
     '=IF([vtotal]="",0,[vtotal]*IF([rateio]="",1,[rateio]))'),
    ("venc", "Vencimento / data de caixa", 13, "in", {"fmt": DATA}),
    ("mescx", "Mês caixa", 10, "f",
     '=IF([venc]<>"",DATE(YEAR([venc]),MONTH([venc]),1),[mes])'),
    ("status", "Status", 10, "in", {"lista": "L_STATUS_DESP"}),
    ("origdiv", "Origem (se crédito/dívida)", 22, "in", {"lista": "L_ORIGEM_DIV"}),
    ("mesfat", "Mês da fatura", 10, "in", {"fmt": MES}),
    ("grupo", "ID grupo (rateio/parcelas)", 14, "in", {}),
    ("vinc", "ID vínculo (conta fixa/dívida)", 14, "in", {}),
    ("classif", "Classificação", 12, "in", {"lista": "L_CLASSIF"}),
    ("origem", "Origem do dado", 16, "in", {"lista": "L_ORIGEM_DADO"}),
    ("idimp", "ID importação", 14, "in", {}),
    ("chave", "Chave duplicidade", 12, "f",
     '=IF([vtotal]="","",LEFT([data]&"|"&ROUND([vtotal],2)&"|"&LOWER(TRIM([desc]))&"|"&[conta]&"|"&[parc],200))'),
    ("dup", "Duplicidade?", 12, "f",
     '=IF([chave]="","",IF(COUNTIF([[chave]],[chave])>1,"⚠ VERIFICAR",""))'),
    ("obs", "Observações", 30, "in", {}),
]

COLS_RECEITA = [
    ("id", "ID", 16, "in", {}),
    ("centro", "Centro", 11, "in", {"lista": "L_CENTRO_REC"}),
    ("tipo", "Tipo de receita", 30, "in", {"lista": "L_TIPO_REC"}),
    ("cliente", "Cliente / origem", 26, "in", {}),
    ("proc", "Processo / contrato", 20, "in", {}),
    ("vcontr", "Valor contratado (R$)", 14, "in", {"fmt": BRL}),
    ("desc", "Desconto (R$)", 11, "in", {"fmt": BRL}),
    ("vprev", "Valor esperado (R$)", 14, "f",
     '=IF([vcontr]="",0,[vcontr]-N([desc]))'),
    ("dprev", "Data prevista", 12, "in", {"fmt": DATA}),
    ("vrec", "Valor recebido (R$)", 14, "in", {"fmt": BRL}),
    ("drec", "Data do recebimento", 12, "in", {"fmt": DATA}),
    ("forma", "Forma de pagamento", 13, "in", {"lista": "L_FORMA"}),
    ("conta", "Conta de destino", 16, "in", {}),
    ("sitinf", "Situação informada", 13, "in", {"lista": "L_SIT_REC"}),
    ("sit", "Situação (calculada)", 15, "f",
     '=IF(AND([vprev]=0,N([vrec])=0),"",IF([sitinf]="Cancelado","Cancelado",'
     'IF([sitinf]="Inadimplente","Inadimplente",IF(N([vrec])>0,'
     'IF(N([vrec])<[vprev]-0.005,"Recebido parcial","Recebido"),'
     'IF(AND([dprev]<>"",[dprev]<DATA_REF),"Atrasado","Previsto")))))'),
    ("saldo", "Saldo a receber (R$)", 14, "f",
     '=IF(OR([sit]="",[sit]="Cancelado",[sit]="Recebido"),0,MAX(0,[vprev]-N([vrec])))'),
    ("mesrec", "Mês recebido", 10, "f",
     '=IF([drec]="","",DATE(YEAR([drec]),MONTH([drec]),1))'),
    ("mesprev", "Mês previsto", 10, "f",
     '=IF([dprev]="","",DATE(YEAR([dprev]),MONTH([dprev]),1))'),
    ("prob", "Probabilidade", 11, "in", {"lista": "L_PROB"}),
    ("pond", "Saldo ponderado (R$)", 14, "f",
     '=[saldo]*IFERROR(VLOOKUP(IF([prob]="","Média",[prob]),T_PROB,2,0),0.6)'),
    ("b18", "Base 18%?", 8, "f", '=IF([tipo]="","",IFERROR(VLOOKUP([tipo],T_TIPO_REC,3,0),"N"))'),
    ("bpre", "Base premiação?", 8, "f", '=IF([tipo]="","",IFERROR(VLOOKUP([tipo],T_TIPO_REC,4,0),"N"))'),
    ("ext", "Receita externa?", 8, "f", '=IF([tipo]="","",IFERROR(VLOOKUP([tipo],T_TIPO_REC,5,0),"S"))'),
    ("atraso", "Dias de atraso", 8, "f",
     '=IF(OR([sit]="Atrasado",[sit]="Inadimplente"),IF([dprev]="","",DATA_REF-[dprev]),"")'),
    ("origem", "Origem do dado", 16, "in", {"lista": "L_ORIGEM_DADO"}),
    ("idimp", "ID importação", 14, "in", {}),
    ("chave", "Chave duplicidade", 12, "f",
     '=IF(AND([vprev]=0,N([vrec])=0),"",LEFT([cliente]&"|"&[proc]&"|"&[dprev]&"|"&[drec]&"|"&ROUND(N([vrec])+[vprev],2),200))'),
    ("dup", "Duplicidade?", 12, "f",
     '=IF([chave]="","",IF(COUNTIF([[chave]],[chave])>1,"⚠ VERIFICAR",""))'),
    ("obs", "Observações", 30, "in", {}),
]

COLS_CARTAO = [
    ("nome", "Cartão (nome usado nos lançamentos)", 22, "in", {}),
    ("banco", "Banco / bandeira", 14, "in", {}),
    ("titular", "Titular", 14, "in", {}),
    ("final", "Final", 7, "in", {}),
    ("centro", "Centro padrão", 11, "in", {"lista": "L_CENTRO"}),
    ("limite", "Limite total (R$)", 13, "in", {"fmt": BRL}),
    ("fech", "Dia fechamento", 9, "in", {}),
    ("venc", "Dia vencimento", 9, "in", {}),
    ("anuid", "Anuidade (R$/ano)", 11, "in", {"fmt": BRL}),
    ("jrot", "Juros rotativo (% a.m.)", 10, "in", {"fmt": "0.00%"}),
    ("jparc", "Juros parcelam. fatura (% a.m.)", 10, "in", {"fmt": "0.00%"}),
    ("ultfat", "Última fatura importada", 11, "in", {"fmt": MES}),
    ("aberto", "Lançado e não pago (R$)", 14, "f", "@ABERTO_CARTAO"),
    ("futuras", "Parcelas futuras (R$)", 14, "f",
     "=SUMIFS(@PAR_SALDO_FUT,@PAR_CREDOR,[nome],@PAR_STATUS,\"Ativo\")"),
    ("comprom", "Comprometido total (R$)", 14, "f", "=IF([nome]=\"\",0,[aberto]+[futuras])"),
    ("usado", "Limite usado informado (R$)", 13, "in", {"fmt": BRL}),
    ("uso", "% do limite usado", 9, "f", '=IF(OR([limite]="",[limite]=0),"",N([usado])/[limite])'),
]
CARTAO_LINHAS = 12  # cartões cadastráveis (linhas 5..16)

COLS_FATURA = [
    ("id", "ID fatura", 14, "in", {}),
    ("cartao", "Cartão", 18, "in", {}),
    ("mes", "Mês da fatura", 10, "in", {"fmt": MES}),
    ("fech", "Fechamento", 11, "in", {"fmt": DATA}),
    ("venc", "Vencimento", 11, "in", {"fmt": DATA}),
    ("total", "Total da fatura (informado)", 14, "in", {"fmt": BRL}),
    ("avista", "Compras à vista", 12, "f", "@FAT_TIPO:Compra"),
    ("parcelas", "Parcelas", 12, "f", "@FAT_TIPO:Parcela"),
    ("juros", "Juros", 11, "f", "@FAT_TIPO:Juros"),
    ("iof", "IOF", 10, "f", "@FAT_TIPO:IOF"),
    ("multa", "Multa + encargos", 11, "f", "@FAT_TIPO:Multa,Encargos"),
    ("tarifas", "Tarifas + anuidade", 11, "f", "@FAT_TIPO:Tarifa,Anuidade"),
    ("dividas", "Parcel. fatura / empréstimos", 13, "f",
     "@FAT_TIPO:Parcelamento de fatura,Empréstimo,Refinanciamento"),
    ("custo", "Custo financeiro (R$)", 13, "f", "=[juros]+[iof]+[multa]+[tarifas]"),
    ("pago", "Valor pago (R$)", 12, "in", {"fmt": BRL}),
    ("dpag", "Data pagamento", 11, "in", {"fmt": DATA}),
    ("naopago", "Saldo não pago (R$)", 12, "f", '=IF([total]="",0,[total]-N([pago]))'),
    ("status", "Status", 12, "in", {"lista": "L_STATUS_FAT"}),
    ("lancado", "Total lançado nas abas", 13, "f", "@FAT_TIPO:*"),
    ("dif", "Diferença conferência", 12, "f", '=IF([total]="","",ROUND([total]-[lancado],2))'),
    ("idimp", "ID importação", 14, "in", {}),
    ("obs", "Observações", 28, "in", {}),
]
FATURA_LINHA_CAB = 20

COLS_PARCEL = [
    ("id", "ID", 14, "in", {}),
    ("credor", "Cartão / credor", 18, "in", {}),
    ("desc", "Descrição", 30, "in", {}),
    ("centro", "Centro", 11, "in", {"lista": "L_CENTRO"}),
    ("cat", "Categoria", 20, "in", {}),
    ("dcompra", "Data da compra", 12, "in", {"fmt": DATA}),
    ("vtotal", "Valor total (R$)", 13, "in", {"fmt": BRL}),
    ("n", "Nº parcelas", 8, "in", {}),
    ("vparc_in", "Valor parcela informado", 12, "in", {"fmt": BRL}),
    ("vparc", "Valor parcela (R$)", 12, "f",
     '=IF(N([vparc_in])>0,[vparc_in],IF(AND(N([vtotal])>0,N([n])>0),[vtotal]/[n],0))'),
    ("mes1", "Mês da 1ª parcela (fatura)", 11, "in", {"fmt": MES}),
    ("mesult", "Mês da última parcela", 11, "f", '=IF([mes1]="","",EDATE([mes1],N([n])-1))'),
    ("ate", "Parcelas até o mês de ref.", 9, "f",
     '=IF([mes1]="",0,MAX(0,MIN(N([n]),(YEAR(MES_REF)-YEAR([mes1]))*12+MONTH(MES_REF)-MONTH([mes1])+1)))'),
    ("rest", "Parcelas restantes", 9, "f", '=IF([mes1]="",0,N([n])-[ate])'),
    ("saldofut", "Saldo futuro (R$)", 13, "f", '=IF([status]="Ativo",[rest]*[vparc],0)'),
    ("custo", "Custo total (R$)", 13, "f", "=[vparc]*N([n])"),
    ("juros", "Juros embutidos (R$)", 12, "f", '=IF(N([vtotal])=0,0,MAX(0,[custo]-[vtotal]))'),
    ("excl", "Já lançado até (mês)", 11, "f",
     '=IFERROR(N(VLOOKUP([credor],T_CARTOES,MATCH("Última fatura importada",H_CARTOES,0),0)),0)'),
    ("origdiv", "Origem", 20, "in", {"lista": "L_ORIGEM_DIV"}),
    ("status", "Status", 11, "in", {"lista": "L_STATUS_PARC"}),
    ("grupo", "ID grupo", 14, "in", {}),
    ("obs", "Observações", 28, "in", {}),
]

COLS_DIVIDA = [
    ("id", "ID", 14, "in", {}),
    ("credor", "Credor", 18, "in", {}),
    ("tipo", "Tipo", 22, "in", {"lista": "L_TIPO_DIV"}),
    ("centro", "Centro", 11, "in", {"lista": "L_CENTRO"}),
    ("origem", "Origem da dívida", 22, "in", {"lista": "L_ORIGEM_DIV"}),
    ("final", "Finalidade", 24, "in", {}),
    ("data", "Data contratação", 12, "in", {"fmt": DATA}),
    ("vorig", "Valor original (R$)", 13, "in", {"fmt": BRL}),
    ("taxa", "Taxa (% a.m.)", 9, "in", {"fmt": "0.00%"}),
    ("cet", "Taxa equivalente a.a.", 9, "f", '=IF([taxa]="","",(1+[taxa])^12-1)'),
    ("n", "Nº parcelas", 8, "in", {}),
    ("vparc", "Valor parcela (R$)", 12, "in", {"fmt": BRL}),
    ("mes1", "Mês 1ª parcela", 10, "in", {"fmt": MES}),
    ("mesult", "Mês última parcela", 10, "f", '=IF([mes1]="","",EDATE([mes1],N([n])-1))'),
    ("pagas", "Parcelas pagas", 8, "in", {}),
    ("rest", "Parcelas restantes", 8, "f", '=IF(N([n])=0,0,N([n])-N([pagas]))'),
    ("sdinf", "Saldo devedor informado (R$)", 13, "in", {"fmt": BRL}),
    ("saldo", "Saldo devedor (R$)", 13, "f",
     '=IF([status]<>"Ativa",0,IF(N([sdinf])>0,[sdinf],[rest]*N([vparc])))'),
    ("jmes", "Juros estimados no mês (R$)", 12, "f", '=IF([status]="Ativa",[saldo]*N([taxa]),0)'),
    ("custo", "Custo total (R$)", 13, "f", "=N([vparc])*N([n])"),
    ("jtot", "Juros totais (R$)", 12, "f", '=IF(N([vorig])=0,0,[custo]-[vorig])'),
    ("viacartao", "Cobrada no cartão", 14, "in", {}),
    ("excl", "Já lançado até (mês)", 10, "f",
     '=IF([viacartao]="",0,IFERROR(N(VLOOKUP([viacartao],T_CARTOES,MATCH("Última fatura importada",H_CARTOES,0),0)),0))'),
    ("status", "Status", 11, "in", {"lista": "L_STATUS_DIV"}),
    ("subst", "Substitui (ID anterior)", 12, "in", {}),
    ("substpor", "Substituída por (ID novo)", 12, "in", {}),
    ("prior", "Prioridade de quitação", 9, "f",
     '=IF([status]<>"Ativa","",COUNTIFS([[status]],"Ativa",[[taxa]],">"&N([taxa]))+1)'),
    ("obs", "Observações", 28, "in", {}),
]

COLS_FIXA = [
    ("id", "ID", 12, "in", {}),
    ("desc", "Descrição", 28, "in", {}),
    ("centro", "Centro", 11, "in", {"lista": "L_CENTRO"}),
    ("cat", "Categoria", 22, "in", {}),
    ("valor", "Valor (R$)", 12, "in", {"fmt": BRL}),
    ("dia", "Dia venc.", 7, "in", {}),
    ("forma", "Forma de pagamento", 13, "in", {"lista": "L_FORMA"}),
    ("conta", "Conta / cartão", 16, "in", {}),
    ("ini", "Início (mês)", 10, "in", {"fmt": MES}),
    ("fim", "Fim (mês)", 10, "in", {"fmt": MES}),
    ("ativa", "Ativa?", 7, "in", {"lista": "L_SN"}),
    ("rateio", "% deste centro", 8, "in", {"fmt": PCT}),
    ("vcentro", "Valor no centro (R$)", 12, "f",
     '=IF([ativa]="S",N([valor])*IF([rateio]="",1,[rateio]),0)'),
    ("ess", "Essencialidade", 13, "in", {"lista": "L_ESSENCIAL"}),
    ("obs", "Observações", 28, "in", {}),
]

COLS_INVEST_MOV = [
    ("id", "ID", 14, "in", {}),
    ("data", "Data", 11, "in", {"fmt": DATA}),
    ("mes", "Mês", 9, "f", '=IF([data]="","",DATE(YEAR([data]),MONTH([data]),1))'),
    ("tipo", "Movimento", 11, "in", {"lista": "L_MOV_INV"}),
    ("classe", "Finalidade", 20, "in", {"lista": "L_CLASSE_INV"}),
    ("produto", "Produto", 22, "in", {}),
    ("inst", "Instituição", 16, "in", {}),
    ("valor", "Valor (R$)", 13, "in", {"fmt": BRL}),
    ("efeito", "Efeito no saldo (R$)", 13, "f",
     '=IF([tipo]="Resgate",-N([valor]),N([valor]))'),
    ("liq", "Liquidez", 12, "in", {}),
    ("vencto", "Vencimento", 11, "in", {"fmt": DATA}),
    ("autor", "Autorizado pela Carol?", 9, "in", {"lista": "L_SN"}),
    ("obs", "Observações", 28, "in", {}),
]
INVEST_LINHA_CAB = 26

COLS_IMPORT = [
    ("id", "ID importação", 16, "in", {}),
    ("quando", "Data/hora", 17, "in", {"fmt": "dd/mm/yyyy hh:mm"}),
    ("arquivo", "Arquivo", 34, "in", {}),
    ("tipo", "Tipo", 16, "in", {}),
    ("origem", "Cartão / conta / sistema", 18, "in", {}),
    ("periodo", "Período", 14, "in", {}),
    ("lidos", "Lidos", 7, "in", {}),
    ("import", "Importados", 9, "in", {}),
    ("dups", "Duplicados ignorados", 10, "in", {}),
    ("pend", "Pendentes de classificação", 11, "in", {}),
    ("total", "Valor total (R$)", 13, "in", {"fmt": BRL}),
    ("hash", "Hash do arquivo", 18, "in", {}),
    ("status", "Status", 12, "in", {}),
    ("obs", "Observações", 40, "in", {}),
]

COLS_LOG = [
    ("quando", "Data/hora", 17, "in", {"fmt": "dd/mm/yyyy hh:mm"}),
    ("autor", "Autor", 14, "in", {}),
    ("aba", "Aba", 22, "in", {}),
    ("registro", "ID do registro", 16, "in", {}),
    ("acao", "Ação", 16, "in", {}),
    ("campo", "Campo", 16, "in", {}),
    ("antes", "Valor anterior", 20, "in", {}),
    ("depois", "Valor novo", 20, "in", {}),
    ("motivo", "Motivo", 36, "in", {}),
    ("idimp", "ID importação", 14, "in", {}),
]

# Capacidade (linhas pré-formatadas com fórmulas) por aba
CAPACIDADE = {
    "rec": 1500, "pes": 3000, "fil": 1500, "esc": 3000,
    "fat": 300, "par": 400, "div": 150, "fix": 200,
    "invmov": 400, "imp": 500, "log": 3000,
}

# Cada aba de tabela: (chave aba, colunas, linha do cabeçalho, capacidade)
TABELAS = {
    "rec": ("rec", COLS_RECEITA, LINHA_CAB, CAPACIDADE["rec"]),
    "pes": ("pes", COLS_DESPESA, LINHA_CAB, CAPACIDADE["pes"]),
    "fil": ("fil", COLS_DESPESA, LINHA_CAB, CAPACIDADE["fil"]),
    "esc": ("esc", COLS_DESPESA, LINHA_CAB, CAPACIDADE["esc"]),
    "car": ("car", COLS_CARTAO, LINHA_CAB, CARTAO_LINHAS),
    "fat": ("car", COLS_FATURA, FATURA_LINHA_CAB, CAPACIDADE["fat"]),
    "par": ("par", COLS_PARCEL, LINHA_CAB, CAPACIDADE["par"]),
    "div": ("div", COLS_DIVIDA, LINHA_CAB, CAPACIDADE["div"]),
    "fix": ("fix", COLS_FIXA, LINHA_CAB, CAPACIDADE["fix"]),
    "invmov": ("inv", COLS_INVEST_MOV, INVEST_LINHA_CAB, CAPACIDADE["invmov"]),
    "imp": ("imp", COLS_IMPORT, LINHA_CAB, CAPACIDADE["imp"]),
    "log": ("log", COLS_LOG, LINHA_CAB, CAPACIDADE["log"]),
}
