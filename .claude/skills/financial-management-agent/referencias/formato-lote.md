# Formato de lote (`cfin-lote`) — fatura ou extrato

Todo documento financeiro vira um lote JSON antes de entrar na planilha.
Valores em reais, ponto como separador decimal. Datas `AAAA-MM-DD`.

## Fatura de cartão

```json
{
  "formato": "cfin-lote",
  "tipo": "fatura",
  "arquivo": "nome-do-arquivo-original.pdf",
  "cartao": "Nome do cartão (igual ao cadastro da aba 06)",
  "titular": "opcional",
  "banco": "opcional",
  "centro_padrao": "Pessoal",
  "mes_fatura": "2027-01",
  "fechamento": "2026-12-28",
  "vencimento": "2027-01-05",
  "total_fatura": 0.00,
  "lancamentos": [
    {
      "data": "2026-12-03",
      "descricao": "TEXTO EXATO DA FATURA",
      "valor": 0.00,
      "parcela": "3/10",
      "id_externo": "opcional (FITID/ID do banco)",
      "centro": "opcional: Pessoal | Filho | Escritório",
      "categoria": "opcional (nome exato da aba 19)",
      "tipo": "opcional (Compra, Parcela, Juros, IOF, Multa, Encargos, Tarifa, Anuidade, Parcelamento de fatura, Empréstimo, Refinanciamento, Estorno, Pagamento de fatura)",
      "origem_divida": "opcional (Consumo | Cobertura de atraso de recebimentos | Despesa essencial | Investimento no escritório | Emergência | Misto)",
      "id_divida": "opcional: ID da dívida da aba 08 que esta parcela paga (não cria parcelamento novo)",
      "rateio": [{"centro": "Pessoal", "pct": 0.5}, {"centro": "Escritório", "pct": 0.5, "categoria": "Internet e telefone"}],
      "obs": "opcional"
    }
  ]
}
```

Regras:
- `mes_fatura` = mês do **vencimento**.
- Valor positivo = gasto; negativo = crédito (estorno, pagamento recebido).
- Inclua **todas** as linhas, inclusive pagamentos, estornos, IOF, juros e anuidade.
- `centro`/`categoria` só quando houver certeza (ou confirmação da Carol): a
  linha entra como "Confirmada". Sem isso o classificador sugere e marca para confirmação.
- Duas compras idênticas no mesmo dia são mantidas (o importador numera as ocorrências).
- Parcela `k/N` cria/atualiza um parcelamento na aba 07 com as parcelas futuras.

## Extrato bancário

```json
{
  "formato": "cfin-lote",
  "tipo": "extrato",
  "conta": "Nome da conta",
  "centro_padrao": "Pessoal",
  "periodo": "12/2026",
  "lancamentos": [
    {"data": "2026-12-05", "descricao": "PIX RECEBIDO ...", "valor": 1500.00},
    {"data": "2026-12-06", "descricao": "PAGTO FATURA ...", "valor": -980.40}
  ]
}
```

Extrato: positivo = entrada, negativo = saída.

## Pacote central → app (`cfin-intercambio`)

Gerado por `central.py exportar-app`; importado no app em Ajustes → Central
Financeira. Campos: `cartoes[]`, `lancamentos[]` (extId `CFIN-…`, tipo
expense/income, data, valor, escopo pessoal/filho/escritorio, categoria,
subcategoria, forma pix/debito/credito/dinheiro, cartao, conta, faturaMes =
mês do FECHAMENTO no padrão do app, parcelaNum/Total, pago), `contasFixas[]`,
`reserva[]`. Despesas não pagas fora do cartão não são criadas no app.

## Sistema do escritório (contas a receber)

JSON (lista ou `{"receivables": [...]}`) ou CSV com as colunas do modelo
`Receivable`: `id, description, amount, dueDate, status (PENDENTE|PARCIAL|PAGO),
paidAmount, paidAt, paymentMethod, revenueType (CONTRATUAL|EXITO|…),
clientName|clientId, processNumber|processId`.
