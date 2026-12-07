import { useRef, useState } from 'react'
import { useLiveQuery } from 'dexie-react-hooks'
import { getSettings } from '../db.js'
import { exportarParaCentral, importarPacoteCentral } from '../utils/central.js'

// Cartao em Ajustes: troca de dados com a Central Financeira 2027 (planilha + agente).
export default function CentralCard() {
  const settings = useLiveQuery(() => getSettings(), [], null)
  const fileRef = useRef(null)
  const [rel, setRel] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function onImport(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setErro('')
    setRel(null)
    setOcupado(true)
    try {
      const r = await importarPacoteCentral(await file.text(), file.name)
      setRel(r)
    } catch (err) {
      setErro(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const log = settings?.centralLog || []

  return (
    <div className="card space-y-3">
      <div>
        <h3 className="font-bold text-slate-700">🧮 Central Financeira 2027</h3>
        <p className="text-xs text-slate-400">
          Troca de dados com a planilha central e o agente financeiro. A importação só acrescenta —
          nada do que já existe no app é alterado ou apagado.
        </p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <button className="btn btn-lg btn-ghost" onClick={exportarParaCentral}>⬆️ Enviar para a Central</button>
        <button className="btn btn-lg btn-ghost" disabled={ocupado} onClick={() => fileRef.current?.click()}>
          {ocupado ? 'Importando...' : '⬇️ Receber da Central'}
        </button>
      </div>
      <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={onImport} />
      <p className="text-[11px] text-slate-400">
        Enviar = gera o backup JSON para o agente atualizar a planilha. Receber = importa o arquivo
        “central-para-app-…json” gerado pelo agente.
      </p>

      {erro && <p className="text-xs text-rose-600 bg-rose-50 rounded-lg p-2">{erro}</p>}
      {rel && (
        <div className="text-xs bg-emerald-50 text-emerald-800 rounded-lg p-2 space-y-0.5">
          <p className="font-semibold">✓ Importação concluída</p>
          <p>{rel.lancamentos} lançamento(s) novo(s) · {rel.duplicados} já existiam</p>
          {rel.cartoesNovos > 0 && <p>{rel.cartoesNovos} cartão(ões) cadastrado(s)</p>}
          {rel.categoriasNovas > 0 && <p>{rel.categoriasNovas} categoria(s) criada(s) (📥)</p>}
          {rel.fixasNovas > 0 && <p>{rel.fixasNovas} conta(s) fixa(s)</p>}
          {rel.reservaNovos > 0 && <p>{rel.reservaNovos} movimento(s) da reserva</p>}
          {rel.pendentesNaoEnviados > 0 && (
            <p>{rel.pendentesNaoEnviados} conta(s) ainda não paga(s) ficaram só na Central (no app, lançamento = dinheiro que já saiu).</p>
          )}
          {rel.semConta > 0 && <p>⚠ {rel.semConta} lançamento(s) sem conta correspondente no app (ficaram sem conta).</p>}
          {rel.erros.length > 0 && <p className="text-rose-600">⚠ {rel.erros.length} erro(s): {rel.erros.slice(0, 3).join('; ')}</p>}
        </div>
      )}

      {log.length > 0 && (
        <details className="text-xs text-slate-500">
          <summary className="cursor-pointer">Histórico de sincronizações ({log.length})</summary>
          <ul className="mt-2 space-y-1">
            {log.slice(0, 10).map((l, i) => (
              <li key={i}>
                <span className="text-slate-400">{new Date(l.quando).toLocaleString('pt-BR')}</span> ·{' '}
                {l.tipo === 'importacao' ? '⬇️' : '⬆️'} {l.descricao}
                {l.erros ? ` · ${l.erros} erro(s)` : ''}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
