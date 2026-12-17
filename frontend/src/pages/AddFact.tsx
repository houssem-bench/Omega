import { useState } from 'react'
import { BAND_NAME, DocDetail, RELATION_NAME, STATUS_NAME } from '../types'

export default function AddFact({ doc, selected, busy, add }: {
  doc: DocDetail; selected: string; busy: boolean; add: (b: Record<string, string>) => Promise<boolean>
}) {
  const [open, setOpen] = useState(false)
  const [subject, setSubject] = useState('')
  const [predicate, setPredicate] = useState('causes')
  const [object, setObject] = useState('')
  const [status, setStatus] = useState('ReportedFact')
  const [quote, setQuote] = useState('')

  const p = doc.predicates.find((x) => x.id === predicate)!
  const of = (kind: string) => doc.entities.filter((e) => e.kind === kind)
  const targets = p.target ? of(p.target).filter((e) => e.id !== subject).map((e) => ({ id: e.id, label: e.label }))
    : p.values.map((v) => ({ id: v, label: BAND_NAME[v] ?? v }))
  const ready = of(p.subject).some((e) => e.id === subject) && targets.some((t) => t.id === object) && quote.trim()

  if (!open) return <button className="link" onClick={() => { setOpen(true); setQuote(selected) }}>Add a missed fact</button>
  return (
    <div className="st">
      <div className="form">
        <select aria-label="Relation" value={predicate} onChange={(e) => { setPredicate(e.target.value); setObject('') }}>
          {doc.predicates.map((x) => <option key={x.id} value={x.id}>{RELATION_NAME[x.id] ?? x.id}</option>)}
        </select>
        <select aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)}>
          <option value="">Subject...</option>
          {of(p.subject).map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}
        </select>
        <select aria-label="Object" value={object} onChange={(e) => setObject(e.target.value)}>
          <option value="">Object...</option>
          {targets.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
        </select>
        <select aria-label="Certainty" value={status} onChange={(e) => setStatus(e.target.value)}>
          {Object.entries(STATUS_NAME).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <div className="form">
        <input aria-label="Quote from the document" placeholder="Quote from the document (select it in the text)"
          value={quote} onChange={(e) => setQuote(e.target.value)} />
        {selected && selected !== quote && <button className="link" onClick={() => setQuote(selected)}>Use selection</button>}
      </div>
      <div className="acts">
        <button disabled={busy || !ready} onClick={async () => {
          if (await add({ document: doc.id, subject, predicate, object, status, quote })) setOpen(false)
        }}>Add</button>
        <button onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </div>
  )
}
