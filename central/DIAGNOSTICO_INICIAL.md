# Diagnóstico inicial — dezembro/2026 (base para janeiro/2027)

Situação em 07/12/2026: a estrutura está pronta, mas **nenhum dado financeiro
real seu foi encontrado** (no Drive havia apenas documentos de clientes e o
código do sistema do escritório). Por regra, nenhum número foi inventado: o
diagnóstico com valores será feito assim que os itens abaixo chegarem.

## O que enviar (em ordem de impacto)

| # | Documento / informação | Para quê |
|---|---|---|
| 1 | **Backup do app** (Ajustes → Central Financeira → Enviar para a Central) | Traz de uma vez lançamentos, cartões, contas fixas e reserva |
| 2 | **Saldos em 01/12/2026** de cada conta (pessoal e PJ) e caixa do escritório | Ponto de partida do fluxo de caixa |
| 3 | **Faturas de dez/2026 e jan/2027** de todos os cartões (PDF, CSV ou OFX) + limite, fechamento, vencimento e juros de cada cartão | Parcelas futuras, juros, comprometimento |
| 4 | **Extratos de nov–dez/2026** (OFX de preferência) | Conciliação e receitas realizadas |
| 5 | **Empréstimos, refinanciamentos, parcelamentos de fatura, cheque especial**: saldo devedor, taxa, parcelas restantes, origem | Prioridade de quitação e custo da dívida |
| 6 | **Contas fixas** (aluguel, escola, plano de saúde, sistemas, internet, contador, funcionários…) com valor e vencimento | Projeção 30/60/90/180 dias |
| 7 | **Receitas dos últimos 6–12 meses** e **honorários a receber** (cliente, processo, valor, data prevista) — idealmente exportação do sistema do escritório | Média, variabilidade, capital de giro, Regra 1 e 2 |
| 8 | **Investimentos atuais** (onde, quanto, liquidez) e reserva de emergência | Posição e Regra 1 |
| 9 | Perfil de risco, objetivos e prazos | Planejamento educacional |

## Decisões que só você pode tomar

1. Quais tipos de receita entram na **base dos 18%** e da **premiação ÷30**
   (aba 19; padrão: honorários contratuais, êxito, consultas, iniciais pagas e
   receitas extras = S; reembolsos e transferências = N).
2. O que significa e para onde vai a **premiação** (quem recebe, quando, de qual conta).
3. **Metas**: meses de reserva de emergência e de capital de giro (padrão 6 e 3).
4. Se a "regra dos potes" do app (60/20/20) deve passar a seguir a regra dos 18%.
5. Confirmar como pessoal/filho/escritório os lançamentos que vierem como
   "PENDENTE DE CLASSIFICAÇÃO" ou "⚠ VERIFICAR".

## O que o diagnóstico vai responder (após os dados)

Quanto entrou, saiu, está a receber e atrasado; dívidas totais e juros pagos;
quanto do cartão cobriu atraso de honorários × consumo; meses em que o caixa
fica negativo; retirada máxima sustentável do escritório; reserva necessária
(3/4/6 meses); proposta de distribuição dos recebimentos com base no seu
histórico real; plano de ação para janeiro/2027.

Comando: `python3 central/central.py diagnostico` (mostra em tempo real o que ainda falta).
