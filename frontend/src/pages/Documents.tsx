import { useCallback, useEffect, useRef, useState } from 'react'
import { api, Review } from '../api'
import { say } from '../Panels'
import type { PageProps } from '../sections'
import { DocDetail, DocStatement, DocSummary, STATUS_NAME } from '../types'

export default function Documents({ onChanged }: PageProps) {
  const [list, setList] = useState<DocSummary[]>([])
  const [id, setId] = useState('notes_intake')
  const [doc, setDoc] = useState<DocDetail | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const cards = useRef<Record<string, HTMLDivElement | null>>({})
  const marks = useRef<Record<string, HTMLElement | null>>({})

  const load = useCallback(async (which: string) => {
    const [all, one] = await Promise.all([api.documents(), api.document(which)])
    setList(all)
    setDoc(one)
  }, [])
  useEffect(() => {
    setPicked([])
    load(id).catch((e) => setErr(e.message))
  }, [id, load])

  async function review(body: Review) {
    setBusy(true)
    setErr('')
    try {
      await api.review(body)
      await load(id)
      onChanged()
      return true
    } catch (e: any) {
      setErr(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  function fromText(ids: string[]) {
    setPicked(ids)
    cards.current[ids[0]]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }

  function fromCard(sid: string) {
    setPicked([sid])
    marks.current[sid]?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }

  const card = (s: DocStatement) => (
    <Card key={s.key + s.id} s={s} busy={busy} on={picked.includes(s.id)} review={review}
      pick={() => fromCard(s.id)} at={(el) => { cards.current[s.id] = el }} />
  )
  const unlocated = new Set(doc?.unlocated)

  return (
    <div className="docs">
      <section className="card pad doclist">
        <h3>Documents</h3>
        {list.map((d) => (
          <button key={d.id} className={d.id === id ? 'on' : ''} onClick={() => setId(d.id)}>
            <b>{d.name}</b>
            <small>{d.reviewed} of {d.statements} reviewed{d.unverified > 0 && `, ${d.unverified} unverified`}</small>
          </button>
        ))}
        <p className="mini">Reviews change the graph and index. The written cartography is not rewritten.</p>
      </section>

      <section className="card pad doctext">
        <h3>{doc?.name ?? 'Loading...'}</h3>
        <div className="text">
          {doc?.segments.map((p, i) => p.ids.length === 0 ? <span key={i}>{p.text}</span> : (
            <mark key={i} className={p.ids.some((x) => picked.includes(x)) ? 'on' : ''} onClick={() => fromText(p.ids)}
              ref={(el) => p.ids.forEach((x) => { if (el) marks.current[x] = el })}>{p.text}</mark>
          ))}
        </div>
      </section>

      <section className="card pad docfacts">
        <h3>Statements from this document</h3>
        {(err || doc?.warning) && <div className="error" role="alert">{err || doc?.warning}</div>}
        {doc?.statements.filter((s) => !unlocated.has(s.id)).map(card)}
        {unlocated.size > 0 && <b className="mini">Quote not found in this document</b>}
        {doc?.statements.filter((s) => unlocated.has(s.id)).map(card)}
      </section>
    </div>
  )
}

function Card({ s, busy, on, review, pick, at }: {
  s: DocStatement; busy: boolean; on: boolean; review: (b: Review) => Promise<boolean>
  pick: () => void; at: (el: HTMLDivElement | null) => void
}) {
  const [open, setOpen] = useState<'' | 'reject' | 'correct'>('')
  const [why, setWhy] = useState('')
  const [object, setObject] = useState(s.object)
  const [status, setStatus] = useState(s.status)
  const names: Record<string, string> = { [s.subject]: s.subject_label, [s.object]: s.object_label }
  const send = async (body: Omit<Review, 'key'>) => { if (await review({ key: s.key, ...body })) setOpen('') }

  return (
    <div ref={at} className={`st${s.inUse ? '' : ' off'}${on ? ' picked' : ''}`}>
      <button className="link say" onClick={pick}>{say(s, (x) => names[x] ?? x)}</button>
      « {s.quote_fr} »<em>{s.quote_en}</em>
      <small>
        {s.statedBy} &bull; {STATUS_NAME[s.status]}{' '}
        {s.verified === false && <span className="no">unverified quote</span>}
        {s.review === 'accept' && <span className="ok">accepted</span>}
      </small>
      {s.note && <small className="no">{s.note}</small>}
      {s.stale && <small className="no">{s.stale}</small>}
      {!s.replaces && (
        <div className="acts">
          {s.review !== 'accept' && s.inUse && <button disabled={busy} onClick={() => send({ verdict: 'accept' })}>Accept</button>}
          {s.inUse && <button disabled={busy} onClick={() => setOpen(open === 'reject' ? '' : 'reject')}>Reject</button>}
          {s.inUse && (s.options.length > 0) && <button disabled={busy} onClick={() => setOpen(open === 'correct' ? '' : 'correct')}>Correct</button>}
          {s.review && <button disabled={busy} onClick={() => send({ verdict: 'undo' })}>Undo</button>}
        </div>
      )}
      {open === 'reject' && (
        <div className="form">
          <input autoFocus placeholder="Reason" aria-label="Reason" value={why} onChange={(e) => setWhy(e.target.value)} />
          <button className="primary" disabled={busy || !why.trim()} onClick={() => send({ verdict: 'reject', reason: why })}>Reject</button>
        </div>
      )}
      {open === 'correct' && (
        <div className="form">
          <select aria-label="Corrected value" value={object} onChange={(e) => setObject(e.target.value)}>
            {s.options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
          </select>
          <select aria-label="Certainty" value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(STATUS_NAME).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <button className="primary" disabled={busy || (object === s.object && status === s.status)}
            onClick={() => send({ verdict: 'correct', change: { object, status } })}>Save</button>
        </div>
      )}
    </div>
  )
}
