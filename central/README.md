# Central Financeira 2027

Banco de dados financeiro central (planilha), motor de cálculo, importadores e
integração com o app **Caixa da Carol**. Usado pelo agente
`financial-management-agent` (`.claude/skills/financial-management-agent/`).

> 🔒 **Este repositório é público.** Dados reais ficam SOMENTE em
> `central/dados/` (ignorado pelo git). O arquivo `CENTRAL_FINANCEIRA_2027.xlsx`
> desta pasta é o **modelo vazio**.

## 1. Levantamento do ambiente (o que existe hoje)

| Item | O que foi encontrado | Consequência para a integração |
|---|---|---|
| App **Caixa da Carol** | PWA React + Vite + Tailwind. Dados no aparelho (IndexedDB via Dexie: `transactions`, `accounts`, `cards`, `categories`, `fixedBills`, `billPayments`, `invoicePayments`, `reserveMovements`, `settings`). Escopos Pessoal / Escritório / Filho já existem. | Não há servidor nem API própria. |
| Sincronização do app | Supabase: tabela `app_state` com **um snapshot JSON inteiro por usuária** (último que grava vence), protegido por login e RLS. | Escrever de fora nesse snapshot concorreria com o app e poderia apagar lançamentos feitos no celular. **Não foi usado.** |
| Import/export do app | Backup JSON completo, restauração (substitui tudo), exportação CSV. | Base da integração por arquivos. |
| Sistema de gestão do escritório | No Google Drive há o `financeiro.ts` de um sistema Next.js + Prisma (contas a receber/pagar, despesas fixas, contratos de honorários, honorários de êxito, auditoria). O código-fonte/banco desse sistema **não está acessível** nesta sessão. | Importador pronto para o modelo `Receivable` (via exportação CSV/JSON); falta uma rota de exportação ou acesso ao sistema. |
| Planilhas/faturas no Drive | A busca encontrou sobretudo documentos de clientes (extratos, CNIS, contratos de honorários de clientes). **Nenhuma planilha financeira pessoal nem fatura sua** foi identificada. | Nada foi importado. Os documentos de clientes não foram usados. |

## 2. Arquitetura escolhida

```
 Faturas / extratos (PDF, CSV, OFX, Excel)      Sistema do escritório (CSV/JSON)
              │  lote "cfin-lote"                          │
              ▼                                            ▼
  ┌─────────────────────────────────────────────────────────────────┐
  │ CENTRAL_FINANCEIRA_2027.xlsx  (central/dados/)  ← banco central  │
  │ 21 abas · fórmulas · validação · log de alterações · backups     │
  └─────────────────────────────────────────────────────────────────┘
        ▲  backup JSON (IDs APP-<uid>)          │ pacote "cfin-intercambio" (IDs CFIN-<id>)
        │  "Enviar para a Central"              ▼  "Receber da Central"
                       App Caixa da Carol (celular)
```

- **Por que não API direta?** O app não tem API, e o único canal remoto
  (snapshot no Supabase) é "tudo ou nada". A troca por pacotes com IDs únicos é
  segura: só acrescenta, nunca sobrescreve, e evita eco (o que veio do app não
  volta para o app e vice-versa).
- **Identificadores**: todo lançamento do app ganhou `uid` (v3 do banco local)
  e os importados da central guardam `extId`. Na planilha: `APP-…`, `F-…`
  (fatura), `X-…` (extrato), `ESC-…` (sistema do escritório), `PARC-…`, `FAT-…`.
- **Registros**: aba 20 (cada importação/sincronização) e aba 21 (cada
  alteração com valor anterior e novo). Antes de gravar, a versão anterior
  vai para `central/dados/backups/`.

## 3. A planilha (21 abas)

| Aba | Conteúdo |
|---|---|
| 01 Dashboard | Seletor de mês e de visão (Consolidado/Pessoal/Filho/Escritório), indicadores e 4 gráficos |
| 02 Receitas | Previsto × recebido, situação calculada (previsto/recebido/parcial/atrasado/inadimplente), probabilidade, flags de base 18%/premiação/receita externa |
| 03/04/05 Despesas | Pessoal / Filho / Escritório — tipo do lançamento separa consumo de juros/IOF/tarifas; rateio para uso misto; origem da dívida; duplicidade |
| 06 Cartões | Cadastro (limite, dias, juros) + faturas com composição calculada e conferência |
| 07 Parcelamentos | Parcelas futuras, juros embutidos, saldo |
| 08 Dívidas | Taxa a.m./a.a., saldo, juros/mês, prioridade de quitação, refinanciamentos encadeados |
| 09 Contas fixas | Recorrentes, essencialidade, rateio |
| 10 Recebimentos previstos | Por mês, ponderado e por faixa de atraso |
| 11 Fluxo de caixa | Dez/2026 → jun/2028, realizado + projetado, alerta de saldo negativo |
| 12 Investimentos | Regra 1 (18%): base, destinado, investido, acumulado, a investir + movimentações |
| 13 Premiações | Regra 2 (÷30): referência e histórico; aprovação só manual |
| 14 Ofertas | Valor e % sobre o recebido |
| 15 Anúncios | Meta/Google/tráfego/marketing, % da receita, CPL, CAC, retorno |
| 16 Capital de giro | Médias, variação, inadimplência, cenários 3/4/6 meses, retirada sustentável |
| 17 Planejamento | Distribuição dos recebimentos (a definir após o diagnóstico) + orçado × realizado por categoria |
| 18 Projeção | Calendário de compromissos (faturas, parcelamentos, fixas) e horizontes 30/60/90/180 dias |
| 19 Categorias | Parâmetros editáveis e listas padronizadas (inclui quais receitas entram nos 18%) |
| 20 Histórico de importações | Cada arquivo/sincronização |
| 21 Log de alterações | Auditoria |

Observações técnicas honestas:
- **Tabelas dinâmicas** não são geradas pelo openpyxl; foram substituídas por
  quadros de fórmulas (SUMIFS) que se atualizam sozinhos (abas 10–18). Você
  pode criar dinâmicas no Excel sobre as abas 02–09 quando quiser.
- Os **gráficos** são recriados a cada gravação pelo agente.
- As fórmulas foram validadas recalculando no LibreOffice: os resultados batem
  com o motor Python (ver `testes/teste_central.py`).

## 4. Comandos

```bash
python3 central/central.py iniciar
python3 central/central.py diagnostico
python3 central/central.py resumo
python3 central/central.py calendario
python3 central/central.py projecao --saldo-atual 1234.56 --eventos
python3 central/central.py posso-comprar 3000 --parcelas 10
python3 central/central.py dividas
python3 central/central.py giro
python3 central/central.py regras
python3 central/central.py fechamento --mes 2026-12
python3 central/central.py importar-fatura fatura.pdf --cartao "Nubank" --mes-fatura 2027-01 --vencimento 2027-01-05 --total 2500
python3 central/central.py importar-extrato extrato.ofx --conta "Conta PJ" --centro-padrao Escritório
python3 central/central.py importar-app caixa-da-carol-backup-2026-12-07.json
python3 central/central.py importar-escritorio contas-a-receber.json
python3 central/central.py exportar-app
python3 testes/teste_central.py        # (rodar de dentro de central/) teste com cenário sintético
```

Requisitos: Python 3.10+ com `openpyxl` (e `pdfplumber` para PDF). O
LibreOffice é opcional (só para o teste das fórmulas).

## 5. Fluxo mensal sugerido

1. Ao longo do mês: lançamentos no app; faturas e extratos enviados ao agente.
2. Semanalmente: "Enviar para a Central" no app → agente importa → `resumo`.
3. Antes de qualquer compra relevante: "posso comprar…?".
4. Fim do mês: `fechamento --mes AAAA-MM` + plano do mês seguinte;
   `exportar-app` para levar ao app o que entrou pela central.
