import { useCallback, useEffect, useRef, useState } from 'react'
import { api, Review } from '../api'
import { say } from '../Panels'
import type { PageProps } from '../sections'
import Results from './Results'
import AddFact from './AddFact'
import { DocDetail, DocStatement, DocSummary, Effect, STATUS_NAME } from '../types'

const open_ = (s: DocStatement) => s.inUse && !s.review && !s.replaces
const doubtful = (s: DocStatement) => s.verified === false || s.status === 'ClinicalHypothesis' || s.status === 'Uncertain'
const FILTERS = [
  { name: 'All', keep: (_: DocStatement) => true },
  { name: 'To review', keep: open_ },
  { name: 'Doubtful', keep: doubtful },
]

export default function Documents({ onChanged }: PageProps) {
  const [list, setList] = useState<DocSummary[]>([])
  const [id, setId] = useState('notes_intake')
  const [doc, setDoc] = useState<DocDetail | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [filter, setFilter] = useState(FILTERS[0])
  const [results, setResults] = useState(false)
  const [selected, setSelected] = useState('')
  const latest = useRef(0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const cards = useRef<Record<string, HTMLDivElement | null>>({})
  const marks = useRef<Record<string, HTMLElement | null>>({})

  const load = useCallback(async (which: string) => {
    const turn = ++latest.current  // only the newest request may fill the page
    const [all, one] = await Promise.all([api.documents(), api.document(which)])
    if (turn !== latest.current) return
    marks.current = {}
    setList(all)
    setDoc(one)
  }, [])
  useEffect(() => {
    setPicked([])
    load(id).catch((e) => setErr(e.message))
  }, [id, load])

  async function change(send: () => Promise<unknown>) {
    setBusy(true)
    setErr('')
    try {
      await send()
      onChanged()
      await load(id).catch(() => setErr('Saved, but the page could not be refreshed. Reload it.'))
      return true
    } catch (e: any) {
      setErr(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  const review = (body: Review) => change(() => api.review(body))

  function fromText(ids: string[]) {
    setPicked(ids)
    if (!cards.current[ids[0]]) setFilter(FILTERS[0])  // its card is filtered out
    requestAnimationFrame(() => cards.current[ids[0]]?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }))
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
  const shown = doc?.statements.filter(filter.keep) ?? []
  const clear = shown.filter((s) => open_(s) && !doubtful(s) && s.status === 'ReportedFact')

  return (
    <div className={results ? 'docs wide' : 'docs'}>
      <section className="card pad doclist">
        <h3>Documents</h3>
        {list.map((d) => (
          <button key={d.id} className={!results && d.id === id ? 'on' : ''} onClick={() => { setResults(false); setId(d.id) }}>
            <b>{d.name}</b>
            <small>{d.reviewed} of {d.statements} reviewed{d.unverified > 0 && `, ${d.unverified} unverified`}</small>
            <progress value={d.reviewed} max={d.statements || 1} aria-label={`${d.name} review progress`} />
          </button>
        ))}
        <button className={results ? 'on' : ''} onClick={() => setResults(true)}><b>Review results</b></button>
        <p className="mini">Reviews change the graph and index. The written cartography is not rewritten.</p>
      </section>

      {results && <Results />}

      {!results && <>
      <section className="card pad doctext">
        <h3>{doc?.name ?? 'Loading...'}</h3>
        <div className="text" onMouseUp={() => setSelected(window.getSelection()?.toString().trim() ?? '')}>
          {doc?.segments.map((p, i) => p.ids.length === 0 ? <span key={i}>{p.text}</span> : (
            <mark key={i} className={p.ids.some((x) => picked.includes(x)) ? 'on' : ''} onClick={() => fromText(p.ids)}
              ref={(el) => p.ids.forEach((x) => { if (el) marks.current[x] = el })}>{p.text}</mark>
          ))}
        </div>
      </section>

      <section className="card pad docfacts">
        <h3>Statements from this document</h3>
        {(err || doc?.warning) && <div className="error" role="alert">{err || doc?.warning}</div>}
        <div className="tools">
          <div className="pills">
            {FILTERS.map((f) => (
              <button key={f.name} className={f === filter ? 'on' : ''} onClick={() => setFilter(f)}>
                {f.name} {doc?.statements.filter(f.keep).length}
              </button>
            ))}
          </div>
          {clear.length > 1 && (
            <button className="primary" disabled={busy} onClick={() => change(() => api.acceptAll(clear.map((s) => s.key)))}>
              Accept {clear.length} reported facts
            </button>
          )}
        </div>
        {doc && <AddFact key={doc.id} doc={doc} selected={selected} busy={busy}
          add={(body) => change(() => api.addFact(body))} />}
        {shown.filter((s) => !unlocated.has(s.id)).map(card)}
        {shown.some((s) => unlocated.has(s.id)) && <b className="mini">Quote not found in this document</b>}
        {shown.filter((s) => unlocated.has(s.id)).map(card)}
        {doc && shown.length === 0 && <p className="mini">Nothing left here.</p>}
      </section>
      </>}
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
  const [effect, setEffect] = useState<Effect | string | null>(null)
  const show = () => {
    setEffect('Working it out...')
    api.preview({ key: s.key, verdict: 'reject' }).then(setEffect, (e) => setEffect(e.message))
  }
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
        {s.review === 'add' && <span className="ok">added by you</span>}
      </small>
      {s.note && <small className="no">{s.note}</small>}
      {s.stale && <small className="no">{s.stale}</small>}
      {!s.replaces && (
        <div className="acts">
          {s.review !== 'accept' && s.review !== 'add' && s.inUse && <button disabled={busy} onClick={() => send({ verdict: 'accept' })}>Accept</button>}
          {s.inUse && s.review !== 'add' && <button disabled={busy} onClick={() => setOpen(open === 'reject' ? '' : 'reject')}>Reject</button>}
          {s.inUse && s.review !== 'add' && (s.options.length > 0) && <button disabled={busy} onClick={() => setOpen(open === 'correct' ? '' : 'correct')}>Correct</button>}
          {s.review && <button disabled={busy} onClick={() => send({ verdict: 'undo' })}>Undo</button>}
        </div>
      )}
      {open === 'reject' && (
        <div className="form">
          <input autoFocus placeholder="Reason" aria-label="Reason" value={why} onChange={(e) => setWhy(e.target.value)} />
          <button className="primary" disabled={busy || !why.trim()} onClick={() => send({ verdict: 'reject', reason: why })}>Reject</button>
          <button className="link" onClick={show}>Show effect</button>
        </div>
      )}
      {open === 'reject' && effect && (typeof effect === 'string' ? <small>{effect}</small> : (
        <div className="effect">
          <small>Index {effect.index[0]} &rarr; {effect.index[1]}</small>
          {effect.loops_broken.map((l) => <small key={'b' + l}>Loop broken: {l.join(' \u2192 ')}</small>)}
          {effect.loops_formed.map((l) => <small key={'f' + l}>Loop formed: {l.join(' \u2192 ')}</small>)}
          {effect.removed.map((r, i) => <small key={i}>Removed: {say(r, (x) => x)}</small>)}
        </div>
      ))}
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
