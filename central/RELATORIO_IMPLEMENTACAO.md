# Relatório de implementação — Central Financeira 2027

Data: 07/12/2026 · Branch: `claude/cool-noether-k1frqr`

## 1. Arquivos criados ou alterados

**Central (Python + planilha)**
- `central/CENTRAL_FINANCEIRA_2027.xlsx`: modelo vazio com as 21 abas.
- `central/central.py`: linha de comando com 23 comandos.
- `central/cfin/config.py`: categorias, tipos, parâmetros e colunas.
- `central/cfin/planilha.py`: monta a planilha (fórmulas, validação, filtros, formatação condicional, gráficos), faz a leitura e a gravação, mantém o log e o backup.
- `central/cfin/motor.py`: os cálculos.
  - Fluxo de caixa, calendário e projeção diária.
  - Regra 18% e premiação ÷30.
  - Capital de giro, dívidas e "posso comprar".
  - Diagnóstico.
- `central/cfin/classificador.py`: classificação automática; o que ela não reconhece vira "PENDENTE DE CLASSIFICAÇÃO".
- `central/cfin/importadores.py`: importa fatura (CSV/OFX/PDF/lote), extrato com conciliação, backup do app e sistema do escritório.
- `central/cfin/relatorios.py`: pacote para o app, fechamento mensal, resumo e calendário.
- `central/testes/teste_central.py`: teste com cenário sintético. Inclui a conferência das fórmulas do Excel no LibreOffice.
- `central/exemplos/lote_fatura_exemplo.json`: exemplo de formato com valores fictícios, rotulados como tal.
- Documentação:
  - `central/README.md`: levantamento do ambiente e arquitetura.
  - `central/DIAGNOSTICO_INICIAL.md`: o que enviar.
  - `central/dados/LEIA-ME.md`.

**Skill**
- `.claude/skills/financial-management-agent/SKILL.md` e `referencias/formato-lote.md`.

**App Caixa da Carol**
- `src/db.js`: versão 3 do banco local; todo lançamento ganha `uid` e `extId`.
- `src/utils/central.js` e `src/components/CentralCard.jsx`: em Ajustes, os botões "Enviar para a Central" e "Receber da Central", com histórico.
- `src/utils/backup.js`: correção. O CSV rotulava lançamentos do Filho como "Pessoal".
- `.gitignore`: dados reais (`central/dados/`) nunca vão para o repositório público.

## 2. Funcionalidades disponíveis

- Receitas: separa previsto de recebido e calcula a situação de cada uma (atrasado/inadimplente).
- Despesas por centro (Pessoal/Filho/Escritório), com rateio de uso misto.
- Juros, IOF, multas, tarifas e anuidades separados do consumo.
- Cartões e parcelamentos com compromissos futuros. Dívidas com prioridade por taxa, origem da dívida e refinanciamento que liquida a dívida antiga sem duplicar.
- Fluxo de caixa de dez/2026 a jun/2028, projeção de 30/60/90/180 dias e meses negativos.
- Calendário de compromissos.
- Regra 1 (18%): destinado × investido × acumulado. Regra 2 (÷30): só cálculo; aprovação manual.
- Ofertas e anúncios (CPL/CAC/retorno). Capital de giro com cenários de 3/4/6 meses e retirada sustentável.
- "Posso comprar?" com resposta VERDE/AMARELO/VERMELHO.
- Fechamento mensal (as 12 perguntas e o plano de ação). Duplicidades marcadas "⚠ VERIFICAR", sem apagar nada.
- Log de importações e de alterações, com backup antes de cada gravação.

## 3. Integrações realizadas

| Integração | Status |
|---|---|
| App → Central (backup JSON, IDs `APP-`) | ✅ Feita e testada de ponta a ponta |
| Central → App (pacote `cfin-intercambio`, IDs `CFIN-`, só acrescenta) | ✅ Feita e testada; reimportar não duplica, sem eco |
| Faturas CSV/OFX | ✅ Automática |
| Faturas PDF | ⚠ Rascunho automático; o agente revisa e completa antes de importar |
| Extratos OFX/CSV com conciliação | ✅ |
| Sistema do escritório (contas a receber) | ⚠ Importador pronto, baseado no modelo `Receivable` do `financeiro.ts`; falta uma exportação real ou acesso ao sistema |
| Supabase direto | ❌ Não feita: exigiria suas credenciais e poderia sobrescrever o snapshot do app |

## 4. Pendências que dependem de você

Os documentos e decisões estão em `DIAGNOSTICO_INICIAL.md`. Em resumo:
- Dados de partida:
  - Saldos em 01/12/2026.
  - Faturas, extratos e cadastro dos cartões.
  - Dívidas e refinanciamentos.
  - Contas fixas.
  - Receitas de 6–12 meses e honorários a receber.
  - Investimentos e reserva.
  - Perfil de risco.
- Decisões:
  - Quais receitas entram na base dos 18% e da premiação.
  - O que é e para onde vai a premiação.
  - Metas de reserva e de giro.
  - Se a regra 60/20/20 do app muda para 18%.
  - `perfil.json` com seus nomes, para reconhecer transferências internas.
- Autorização: publicar o app atualizado (a versão 3 do banco migra sozinha, sem perda de dados).
- Atenção: o repositório é **público**. Os dados ficam só em `central/dados/` (fora do git). Considere torná-lo privado.
