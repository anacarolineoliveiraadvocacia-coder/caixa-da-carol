"""Classificação de lançamentos de fatura/extrato por regras de palavras-chave.

Princípios:
  * custos financeiros (juros, IOF, multa, encargos, tarifa, anuidade) são
    identificados de forma determinística — nunca viram "consumo";
  * tudo o que vier de palavra-chave é SUGESTÃO ("Sugerida") e deve ser
    confirmado pela Carol;
  * o que não casar com nenhuma regra vai para "PENDENTE DE CLASSIFICAÇÃO".
  * nenhuma regra inventa informação: só usa o texto do próprio lançamento.

As regras ficam em listas simples para a Carol (ou o agente) acrescentar
novos estabelecimentos com o tempo. Regras pessoais podem ser colocadas em
central/dados/regras_extra.json (não versionado):
  [{"padrao": "PADARIA DO ZE", "centro": "Pessoal", "categoria": "Alimentação"}]
"""
from __future__ import annotations

import json
import re
import unicodedata

from . import config as C


def normalizar(txt: str) -> str:
    t = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


# (regex, tipo do lançamento) — custos financeiros e operações de crédito
REGRAS_TIPO = [
    (r"\bIOF\b", "IOF"),
    (r"\bJUROS?\b|\bJRS\b|ROTATIVO", "Juros"),
    (r"\bMULTA\b|\bMORA\b", "Multa"),
    (r"\bENCARGO", "Encargos"),
    (r"\bANUIDADE\b", "Anuidade"),
    (r"\bTARIFA\b|\bTAR\b|AVALIACAO EMERG|SEGURO (FATURA|CARTAO)|PROTECAO (FATURA|CARTAO)", "Tarifa"),
    (r"PARCELAMENTO DE FATURA|PARC(ELAMENTO)? ?FAT|FATURA PARCELADA|PARCELAMENTO DO SALDO|ACORDO FATURA", "Parcelamento de fatura"),
    (r"\bSAQUE\b|EMPRESTIMO|CREDITO PESSOAL|CREDITO NO CARTAO|ANTECIPACAO", "Empréstimo"),
    (r"REFINANC|RENEGOC", "Refinanciamento"),
    (r"\bESTORNO\b|\bCREDITO DE\b|DEVOLUCAO|REEMBOLSO", "Estorno"),
    (r"PAGAMENTO (EFETUADO|RECEBIDO|DE FATURA|FATURA)|PAGTO FATURA|PAG FATURA|PAGAMENTO - OBRIGADO|^PAGAMENTO$", "Pagamento de fatura"),
]

# (regex, centro, categoria). Primeira que casar vence.
REGRAS_CATEGORIA = [
    # Escritório
    (r"FACEBK|FACEBOOK|META ?ADS|FB\.ME|INSTAGRAM ADS", "Escritório", "Meta Ads"),
    (r"GOOGLE ?\*?ADS|GOOGLE ADWORDS|ADS GOOGLE", "Escritório", "Google Ads"),
    (r"TIKTOK ADS|LINKEDIN ADS|KWAI ADS", "Escritório", "Anúncios e tráfego pago"),
    (r"JUSBRASIL|ASTREA|PROJURIS|ADVBOX|PREVIDENCIARISTA|CALCULO ?JURIDICO|LEGALONE|LEGAL ONE|ESCAVADOR|DIGESTO|JUIT|TURIVIUS|CJ ?CALC|PREV ?CALC|COGNITO", "Escritório", "Softwares jurídicos"),
    (r"CERTISIGN|SERASA EXPERIAN CERT|CERTIFICADO DIGITAL|VALID CERT|SOLUTI", "Escritório", "Softwares jurídicos"),
    (r"OPENAI|CHATGPT|ANTHROPIC|CLAUDE\.AI|CANVA|NOTION|GOOGLE ?\*?WORKSPACE|GSUITE|MICROSOFT|OFFICE ?365|DROPBOX|ZAPSIGN|CLICKSIGN|DOCUSIGN|ZOOM|RD STATION|HOSTINGER|REGISTRO\.BR|GODADDY|WIX|VERCEL|NETLIFY|SUPABASE", "Escritório", "Assinaturas"),
    (r"\bOAB\b|CAASA|CAAB", "Escritório", "Despesas administrativas"),
    (r"\bCUSTAS\b|\bDAJE\b|\bGRU\b|TRIBUNAL|\bTJ[A-Z]{2}\b|DILIGENCIA|CARTORIO", "Escritório", "Custas processuais"),
    (r"CONTABIL|CONTADOR|CONTABILIDADE", "Escritório", "Contabilidade"),
    (r"KALUNGA|PAPELARIA|GRAFICA|XEROX|COPIADORA", "Escritório", "Material de escritório"),
    (r"SIMPLES NACIONAL|\bPGDAS|\b(PGTO|PAGTO|PAGAMENTO)\s+(DO\s+)?DAS\b|\bDAS\s+(SIMPLES|MEI)\b|^DAS\b|\bISS\b|\bDARF\b|RECEITA FEDERAL|PREFEITURA", "Escritório", "Impostos"),
    (r"HOTMART|EDUZZ|KIWIFY|UDEMY|ALURA|CURSO|ESA OAB|CONGRESSO|SEMINARIO", "Escritório", "Cursos e capacitação"),
    # Filho
    (r"FRALDA|PAMPERS|HUGGIES|PERSONAL BABY|MAMYPOKO|BABYSEC", "Filho", "Fraldas e higiene"),
    (r"PBKIDS|PB KIDS|RI ?HAPPY|BRINQUEDO|TOYS", "Filho", "Brinquedos"),
    (r"ESCOLA|COLEGIO|CRECHE|BERCARIO|EDUCACAO INFANTIL", "Filho", "Escola e educação"),
    (r"PEDIATR|ODONTOPED", "Filho", "Consultas"),
    (r"CARTER|BABY ?KIDS|KIDS STORE|ALAKAZOO|PUC KIDS|TIP ?TOP|HERING KIDS|MALWEE KIDS", "Filho", "Vestuário"),
    (r"BUFFET INFANTIL|FESTA INFANTIL", "Filho", "Festas e comemorações"),
    # Pessoal
    (r"IGREJA|DIZIMO|OFERTA|MINISTERIO|PARÓQUIA|PAROQUIA", "Pessoal", "Ofertas e contribuições"),
    (r"UNIMED|HAPVIDA|AMIL|BRADESCO SAUDE|SULAMERICA|SUL AMERICA|NOTRE ?DAME|PLANSERV|CASSI|GEAP", "Pessoal", "Plano de saúde"),
    (r"SMART ?FIT|SELFIT|BLUEFIT|ACADEMIA|BODYTECH|CROSSFIT|PILATES", "Pessoal", "Academia"),
    (r"CABELEIR|SALAO|HAIR|ESCOVA|BARBEAR", "Pessoal", "Cabelo"),
    (r"MANICURE|ESTETICA|SPA\b|SEPHORA|BOTICARIO|NATURA|EUDORA|AVON|BELEZA", "Pessoal", "Beleza e cuidados pessoais"),
    (r"NETFLIX|SPOTIFY|DISNEY|PRIME VIDEO|AMAZON PRIME|HBO|MAX\.COM|GLOBOPLAY|DEEZER|YOUTUBE PREMIUM|CINEMA|CINEMARK|INGRESSO", "Pessoal", "Lazer"),
    (r"IFOOD|RAPPI|RESTAURANTE|LANCHONETE|BURGER|PIZZ|OUTBACK|MC ?DONALDS|MCDONALDS|BOBS|SUBWAY|CHURRASC|SUSHI|BAR E |CAFE|CAFETERIA", "Pessoal", "Restaurantes"),
    (r"SUPERMERC|ATACAD|ASSAI|ATAKAREJO|HIPERMERC|CARREFOUR|G ?BARBOSA|EXTRA HIPER|PAO DE ACUCAR|MERCADINHO|HORTIFRUTI|SACOLAO|PERINI", "Pessoal", "Supermercado"),
    (r"PADARIA|PANIFICADORA|ACOUGUE|EMPORIO", "Pessoal", "Alimentação"),
    (r"POSTO|SHELL|IPIRANGA|PETROBRAS|BR MANIA|COMBUSTIVEL|GASOLINA|ALE COMBUST", "Pessoal", "Combustível"),
    (r"UBER|99 ?APP|\b99 ?POP|99TAXI|\b99 ?RIDE|^(DL\*)?99\*?$|CABIFY|ESTACIONAMENTO|ESTAPAR|SEM PARAR|CONECTCAR|VELOE|PEDAGIO|METRO|ONIBUS", "Pessoal", "Transporte"),
    (r"COELBA|NEOENERGIA|ENEL|CEMIG|LIGHT S|COPEL|CELPE|COSERN|EQUATORIAL|ENERGISA", "Pessoal", "Energia"),
    (r"EMBASA|SABESP|CEDAE|COPASA|COMPESA|SANEAGO|CAGECE", "Pessoal", "Água"),
    (r"CLARO|VIVO|\bTIM\b|\bOI\b|NEXTEL", "Pessoal", "Telefone"),
    (r"NET VIRTUA|FIBRA|INTERNET|BRISANET|DESKTOP", "Pessoal", "Internet"),
    (r"ALUGUEL|CONDOMINIO|IMOBILIARIA|IPTU", "Pessoal", "Moradia"),
    (r"RENNER|C ?& ?A\b|RIACHUELO|ZARA|HERING|SHEIN|MARISA|CENTAURO|NETSHOES|LOJAS AMERICANAS ROUPA|ARezzo|AREZZO|SCHUTZ|CALCADOS", "Pessoal", "Vestuário"),
    (r"FARMACIA|DROGA|PAGUE MENOS|RAIA|PANVEL|DROGASIL|EXTRAFARMA|LABORATORIO|CLINICA|CONSULTORIO", "Pessoal", "Saúde (farmácia/consultas)"),
    (r"AMAZON|MERCADO ?LIVRE|MERCADOLIVRE|SHOPEE|MAGALU|MAGAZINE LUIZA|AMERICANAS|ALIEXPRESS|TEMU|CASAS BAHIA", "Pessoal", "Compras pessoais"),
]

# Estabelecimentos que, embora tenham regra, são ambíguos entre centros:
# a sugestão é registrada, mas com aviso para confirmação.
AMBIGUOS = {
    "Saúde (farmácia/consultas)": "Pode ser do filho (Medicamentos/Consultas).",
    "Telefone": "Pode ser do escritório (Internet e telefone) — informe o rateio.",
    "Internet": "Se usada no escritório, informe o rateio.",
    "Transporte": "Se foi deslocamento para fórum/cliente, é do escritório.",
    "Combustível": "Uso misto? Informe o % do escritório.",
    "Compras pessoais": "Marketplace: verifique o item (pode ser do filho ou do escritório).",
    "Supermercado": "Itens do filho podem ser separados (Alimentação/Fraldas).",
    "Assinaturas": "Confirme se é ferramenta de trabalho ou uso pessoal.",
}


def _extras():
    try:
        with open(C.DADOS / "regras_extra.json", encoding="utf-8") as f:
            return [(r["padrao"].upper(), r["centro"], r["categoria"]) for r in json.load(f)]
    except (FileNotFoundError, ValueError, KeyError):
        return []


CAT_FIN = {
    "Pessoal": {"Juros": "Juros", "IOF": "Juros", "Multa": "Juros", "Encargos": "Juros",
                "Tarifa": "Despesas bancárias", "Anuidade": "Cartões de crédito",
                "Parcelamento de fatura": "Parcelamentos", "Empréstimo": "Empréstimos",
                "Refinanciamento": "Empréstimos"},
    "Escritório": {"Juros": "Juros e encargos financeiros", "IOF": "Juros e encargos financeiros",
                   "Multa": "Juros e encargos financeiros", "Encargos": "Juros e encargos financeiros",
                   "Tarifa": "Tarifas bancárias", "Anuidade": "Tarifas bancárias",
                   "Parcelamento de fatura": "Parcelamentos", "Empréstimo": "Parcelamentos",
                   "Refinanciamento": "Parcelamentos"},
}


def classificar(descricao: str, centro_padrao: str = "Pessoal") -> dict:
    """Retorna dict(tipo, centro, categoria, classificacao, aviso)."""
    t = normalizar(descricao)
    tipo = None
    for rx, tp in REGRAS_TIPO:
        if re.search(rx, t):
            tipo = tp
            break
    if tipo in ("Pagamento de fatura", "Estorno"):
        return dict(tipo=tipo, centro=centro_padrao, categoria=C.PENDENTE if tipo == "Estorno" else "Cartões de crédito",
                    classificacao="Sugerida",
                    aviso="Pagamento de fatura não é gasto novo (liquidação)." if tipo == "Pagamento de fatura"
                    else "Estorno: associe à compra original.")
    if tipo:
        centro = centro_padrao if centro_padrao in CAT_FIN else "Pessoal"
        return dict(tipo=tipo, centro=centro, categoria=CAT_FIN[centro][tipo],
                    classificacao="Sugerida",
                    aviso="Custo financeiro: confirme a qual centro pertence a dívida que gerou o encargo.")
    for padrao, centro, cat in _extras():
        if padrao in t:
            return dict(tipo=None, centro=centro, categoria=cat, classificacao="Sugerida", aviso="Regra pessoal.")
    for rx, centro, cat in REGRAS_CATEGORIA:
        if re.search(rx, t):
            return dict(tipo=None, centro=centro, categoria=cat, classificacao="Sugerida",
                        aviso=AMBIGUOS.get(cat, ""))
    return dict(tipo=None, centro=centro_padrao, categoria=C.PENDENTE, classificacao="PENDENTE",
                aviso="Não identificado — informe categoria e centro.")


RX_PARCELA = re.compile(r"(?:PARC(?:ELA)?\.?\s*)?\b(\d{1,2})\s*(?:/|DE)\s*(\d{1,2})\b")


def extrair_parcela(descricao: str):
    """'LOJA X 03/10' ou 'PARC 3 DE 10' -> (3, 10). Ignora datas (dd/mm)."""
    t = normalizar(descricao)
    for m in RX_PARCELA.finditer(t):
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= b <= 48 and b >= 2:
            # evita confundir com data dd/mm quando o texto não fala de parcela
            if "PARC" not in t and b <= 12 and a <= 31 and m.start() < 6:
                continue
            return a, b
    return None
