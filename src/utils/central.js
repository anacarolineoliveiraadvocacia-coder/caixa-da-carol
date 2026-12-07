// Integracao com a CENTRAL FINANCEIRA 2027 (planilha + agente financeiro).
//
// Nao existe API de servidor no app (os dados ficam no aparelho e, opcionalmente,
// num snapshot no Supabase). Por isso a integracao e feita por PACOTES de
// intercambio padronizados, com identificadores unicos:
//
//   app -> central : backup JSON do app (todos os lancamentos tem `uid`)
//   central -> app : pacote "cfin-intercambio" (cada item tem `extId` = "CFIN-...")
//
// Regras de seguranca da importacao:
//   * so ACRESCENTA registros; nunca altera nem apaga o que ja existe;
//   * um extId ja presente e ignorado (sem duplicidade);
//   * despesas ainda NAO pagas (exceto cartao) nao viram lancamento, porque no
//     app todo lancamento ja e dinheiro que saiu da conta;
//   * cada importacao fica registrada em settings.centralLog.
import { db, getSettings, saveSettings } from '../db.js'
import { exportarJSON } from './backup.js'

const ESCOPOS = ['pessoal', 'filho', 'escritorio']
const METODOS = ['pix', 'debito', 'credito', 'dinheiro']

export async function exportarParaCentral() {
  await exportarJSON()
  await registrarLog({ tipo: 'exportacao', descricao: 'Backup gerado para a Central Financeira' })
}

async function registrarLog(item) {
  const s = await getSettings()
  const log = Array.isArray(s.centralLog) ? s.centralLog : []
  const novo = [{ quando: new Date().toISOString(), ...item }, ...log].slice(0, 30)
  await saveSettings({ centralLog: novo })
}

const norm = (s) => String(s || '').trim().toLowerCase()

export async function importarPacoteCentral(texto, nomeArquivo = '') {
  let pac
  try {
    pac = JSON.parse(texto)
  } catch (e) {
    throw new Error('Arquivo não é um JSON válido.')
  }
  if (pac.formato !== 'cfin-intercambio') {
    throw new Error('Este arquivo não é um pacote da Central Financeira (formato cfin-intercambio).')
  }

  const rel = {
    lancamentos: 0, duplicados: 0, pendentesNaoEnviados: 0, cartoesNovos: 0,
    categoriasNovas: 0, fixasNovas: 0, reservaNovos: 0, semConta: 0, erros: []
  }

  await db.transaction(
    'rw',
    [db.transactions, db.cards, db.accounts, db.categories, db.fixedBills, db.reserveMovements],
    async () => {
      const [txs, cards, accounts, categories, fixas, reserva] = await Promise.all([
        db.transactions.toArray(), db.cards.toArray(), db.accounts.toArray(),
        db.categories.toArray(), db.fixedBills.toArray(), db.reserveMovements.toArray()
      ])
      const extTx = new Set(txs.map((t) => t.extId).filter(Boolean))
      const extFix = new Set(fixas.map((f) => f.extId).filter(Boolean))
      const extRes = new Set(reserva.map((r) => r.extId).filter(Boolean))
      const cardPorNome = new Map(cards.map((c) => [norm(c.name), c]))
      const contaPorNome = new Map(accounts.map((a) => [norm(a.name), a]))
      const catKey = (scope, name) => `${scope}||${norm(name)}`
      const catMap = new Map(categories.map((c) => [catKey(c.scope, c.name), c]))
      let ordemCartao = cards.length

      // 1) Cartoes (so cria os que nao existem; nunca altera os existentes)
      for (const c of pac.cartoes || []) {
        if (!c.nome || cardPorNome.has(norm(c.nome))) continue
        const rec = {
          name: c.nome,
          cor: '#0f766e',
          limiteTotal: Number(c.limite) || 0,
          usoInicial: 0,
          diaFechamento: Number(c.diaFechamento) || 25,
          diaVencimento: Number(c.diaVencimento) || 5,
          ativo: true,
          ordem: ordemCartao++,
          createdAt: new Date().toISOString()
        }
        rec.id = await db.cards.add(rec)
        cardPorNome.set(norm(c.nome), rec)
        rel.cartoesNovos++
      }

      async function categoria(scope, nome) {
        const nm = nome || 'Outros'
        const k = catKey(scope, nm)
        if (catMap.has(k)) return catMap.get(k)
        const nova = { name: nm, emoji: '📥', scope, subs: [], ativo: true, ordem: 90, isDefault: false }
        nova.id = await db.categories.add(nova)
        catMap.set(k, nova)
        rel.categoriasNovas++
        return nova
      }

      // 2) Lancamentos
      for (const l of pac.lancamentos || []) {
        try {
          if (!l.extId || extTx.has(l.extId)) { rel.duplicados++; continue }
          const scope = ESCOPOS.includes(l.escopo) ? l.escopo : 'pessoal'
          const method = METODOS.includes(l.forma) ? l.forma : 'pix'
          const ehCredito = l.tipo === 'expense' && method === 'credito'
          if (l.tipo === 'expense' && !ehCredito && l.pago === false) {
            rel.pendentesNaoEnviados++
            continue
          }
          const cat = await categoria(scope, l.categoria)
          const sub = (cat.subs || []).find((x) => norm(x.name) === norm(l.subcategoria)) || null
          const card = ehCredito ? cardPorNome.get(norm(l.cartao)) : null
          const conta = !ehCredito ? contaPorNome.get(norm(l.conta)) : null
          if (!ehCredito && l.conta && !conta) rel.semConta++
          const valor = Math.abs(Number(l.valor) || 0)
          if (!valor || !l.data) continue
          await db.transactions.add({
            amount: valor,
            description: l.descricao || cat.name,
            date: l.data,
            scope,
            type: l.tipo === 'income' ? 'income' : 'expense',
            method: l.tipo === 'income' && method === 'credito' ? 'pix' : method,
            categoryId: cat.id,
            category: cat.name,
            subcategoryId: sub ? sub.id : null,
            subcategory: sub ? sub.name : (l.subcategoria || null),
            accountId: conta ? conta.id : null,
            cardId: card ? card.id : null,
            invoiceMonth: ehCredito ? (l.faturaMes || l.data.slice(0, 7)) : null,
            parcelaNum: l.parcelaNum || null,
            parcelaTotal: l.parcelaTotal || null,
            extId: l.extId,
            origem: 'central',
            createdAt: new Date().toISOString()
          })
          extTx.add(l.extId)
          rel.lancamentos++
        } catch (e) {
          rel.erros.push(`${l.extId}: ${e.message}`)
        }
      }

      // 3) Contas fixas
      for (const f of pac.contasFixas || []) {
        if (!f.extId || extFix.has(f.extId)) continue
        const scope = ESCOPOS.includes(f.escopo) ? f.escopo : 'pessoal'
        const jaExiste = fixas.some((x) => norm(x.name) === norm(f.nome) && x.scope === scope)
        if (jaExiste) continue
        const cat = await categoria(scope, f.categoria)
        const subF = (cat.subs || []).find((x) => norm(x.name) === norm(f.subcategoria)) || null
        await db.fixedBills.add({
          subcategoryId: subF ? subF.id : null,
          subcategory: subF ? subF.name : null,
          name: f.nome,
          amount: Number(f.valor) || 0,
          dueDay: Math.min(28, Math.max(1, Number(f.diaVencimento) || 1)),
          scope,
          categoryId: cat.id,
          category: cat.name,
          method: METODOS.includes(f.forma) && f.forma !== 'credito' ? f.forma : 'pix',
          accountId: null,
          active: f.ativa !== false,
          extId: f.extId,
          createdAt: new Date().toISOString()
        })
        extFix.add(f.extId)
        rel.fixasNovas++
      }

      // 4) Reserva de emergencia
      for (const r of pac.reserva || []) {
        if (!r.extId || extRes.has(r.extId)) continue
        await db.reserveMovements.add({
          type: r.tipo === 'retirada' ? 'retirada' : 'aporte',
          amount: Number(r.valor) || 0,
          date: r.data,
          note: r.nota || 'Central Financeira',
          extId: r.extId,
          createdAt: new Date().toISOString()
        })
        extRes.add(r.extId)
        rel.reservaNovos++
      }
    }
  )

  await registrarLog({
    tipo: 'importacao',
    arquivo: nomeArquivo,
    descricao: `${rel.lancamentos} lançamento(s), ${rel.duplicados} já existiam, ${rel.cartoesNovos} cartão(ões), ${rel.fixasNovas} conta(s) fixa(s), ${rel.reservaNovos} mov. de reserva`,
    erros: rel.erros.length
  })
  return rel
}
