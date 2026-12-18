import { useEffect, useState } from 'react'
import { api } from '../api'
import { ConceptList, DocSummary, NewConcept } from '../types'

const WEAK = 80
const DONE: Record<string, string> = { map: 'means', child: 'new class under', reject: 'rejected' }

/** Card 5 of the dashboard: terms the ontology lacks. Nothing here changes the schema. */
export default function Concepts() {
  const [list, setList] = useState<ConceptList | null>(null)
  const [docs, setDocs] = useState<DocSummary[]>([])
  const [term, setTerm] = useState('')
  const [quote, setQuote] = useState('')
  const [doc, setDoc] = useState('notes_intake')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    Promise.all([api.concepts(), api.documents()]).then(([c, d]) => { setList(c); setDocs(d) }).catch((e) => setErr(e.message))
  }, [])

  const run = async (call: () => Promise<ConceptList>) => {
    setBusy(true)
    setErr('')
    try { setList(await call()); return true } catch (e: any) { setErr(e.message); return false } finally { setBusy(false) }
  }
  const add = async () => {
    if (await run(() => api.proposeConcept({ term, quote, document: doc }))) { setTerm(''); setQuote('') }
  }

  const c = list?.counts
  return (
    <section className="card pad">
      <h3>New concepts</h3>
      {c && (
        <div className="figures">
          <Figure n={c.pending} label="waiting" /><Figure n={c.map} label="mapped" />
          <Figure n={c.child} label="proposed as a child" /><Figure n={c.reject} label="rejected" />
        </div>
      )}
      <div className="form">
        <input value={term} maxLength={100} placeholder="Term" aria-label="Term" onChange={(e) => setTerm(e.target.value)} />
        <select value={doc} aria-label="Document" onChange={(e) => setDoc(e.target.value)}>
          {docs.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </div>
      <div className="form">
        <input value={quote} placeholder="Quote from the document" aria-label="Quote" onChange={(e) => setQuote(e.target.value)} />
        <button className="primary" disabled={busy || !term.trim() || !quote.trim()} onClick={add}>Queue</button>
      </div>
      {err && <p className="error" role="alert">{err}</p>}
      {list?.concepts.map((x) => <Row key={x.id} x={x} busy={busy} decide={(v, t) => run(() => api.decideConcept(x.id, v, t))} />)}
      {c && c.child > 0 && <a className="link" href={api.conceptsExportUrl} download>Export proposed classes for Protégé</a>}
      <p className="mini">Matched by spelling only. The schema is never changed from here.</p>
    </section>
  )
}

function Figure({ n, label }: { n: number; label: string }) {
  return <div className="figure"><b>{n}</b><small>{label}</small></div>
}

function Row({ x, busy, decide }: { x: NewConcept; busy: boolean; decide: (v: string, t: string | null) => Promise<boolean> }) {
  const [target, setTarget] = useState(x.target ?? x.candidates[0]?.id ?? '')
  const picked = x.candidates.find((k) => k.id === target)
  if (x.verdict !== 'pending') {
    const to = x.candidates.find((k) => k.id === x.target)?.label ?? x.target
    return (
      <div className="entry">
        <b>{x.term}</b> <small>{DONE[x.verdict]} {to}</small>
        <button className="link" disabled={busy} onClick={() => decide('pending', null)}>Undo</button>
      </div>
    )
  }
  return (
    <div className="entry">
      <b>{x.term}</b> <small>« {x.quote} »</small>
      {x.candidates.length === 0 && <small>No known term shares a word with it.</small>}
      <div className="form">
        <select value={target} aria-label="Closest known term" hidden={x.candidates.length === 0} onChange={(e) => setTarget(e.target.value)}>
          {x.candidates.map((k) => <option key={k.id} value={k.id}>{k.label} ({k.source}, {k.score}{k.via ? `, via ${k.via}` : ''})</option>)}
        </select>
      </div>
      {picked && picked.score < WEAK && <small className="no">Weak match: check it before using it.</small>}
      <div className="acts">
        <button disabled={busy || !target} onClick={() => decide('map', target)}>Same as this</button>
        <button disabled={busy || !target || picked?.source === 'value'} onClick={() => decide('child', target)}>New class under it</button>
        <button disabled={busy} onClick={() => decide('reject', null)}>Reject</button>
      </div>
    </div>
  )
}
