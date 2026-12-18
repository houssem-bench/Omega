import { useEffect, useState } from 'react'
import { api } from '../api'
import { Anchor, Link, Points, RELATION_NAME, SOURCE_NAME, STATUS_NAME, TItem, TLoop, Treatments as Data, WorkNote } from '../types'

const STATUSES = ['idea', 'trying', 'set aside']
const FOOTER = 'Suggestions from the graph. The practitioner decides; nothing here is a prescription.'

export default function Treatments() {
  const [t, setT] = useState<Data | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.treatments().then(setT).catch((e) => setErr(e.message)) }, [])

  const save = async (loop: string[], text: string, status: string) => {
    setErr('')
    try { setT(await api.note({ loop, text, status })); return true } catch (e: any) { setErr(e.message); return false }
  }

  return (
    <div className="treat">
      {err && <div className="error bar" role="alert">{err}</div>}
      {!t && !err && <p className="mini">Loading...</p>}
      {t && <>
        <div className="treat-cols">
          <div className="loops">
            <PointsCard p={t.points} />
            {t.loops.length === 0 && <section className="card pad"><p className="mini">No loop in the graph.</p></section>}
            {t.loops.map((l) => <LoopCard key={l.id} loop={l} save={save} />)}
          </div>
          <aside className="treat-side">
            <section className="card pad">
              <h3>Little-used resources</h3>
              <p className="mini">They ease at most one item.</p>
              {t.under_used.length ? t.under_used.map((i) => <Chip key={i.id} item={i} />) : <p className="mini">None.</p>}
            </section>
            {t.orphans.length > 0 && (
              <section className="card pad">
                <h3>Notes on loops no longer in the graph</h3>
                {t.orphans.map((n) => <Orphan key={n.loop.join('>')} n={n} save={save} />)}
              </section>
            )}
            {t.sample && <p className="mini">These links come from hand-written sample answers.</p>}
          </aside>
        </div>
        <footer className="advice" role="note">{FOOTER}</footer>
      </>}
    </div>
  )
}

function PointsCard({ p }: { p: Points | null }) {
  if (!p) return <section className="card pad"><p className="mini">No points to work on yet. Run: make precompute</p></section>
  return (
    <section className="card pad points">
      <h3>Points to work on <span className={`badge ${p.badge ?? ''}`}>{p.badge}</span></h3>
      <p className="tag">Draft: practitioner review required</p>
      {p.sections.map((s, n) => (
        <div key={n}>
          {s.heading && <h4>{s.heading}</h4>}
          <ul>
            {s.points.map((x, i) => (
              <li key={i}>{x.text}{x.anchors.map((a) => <AnchorChip key={a.id} a={a} />)}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}

function AnchorChip({ a }: { a: Anchor }) {
  const [open, setOpen] = useState(false)
  return (
    <span className="anchor">
      <button className="chip" style={{ borderColor: a.colour ?? undefined }} aria-expanded={open}
        title="Where this sits in the graph" onClick={() => setOpen(!open)}>{a.label}</button>
      {open && (
        <span className="proof">
          <small>
            {a.axes.join(', ') || 'no axis'} &bull; {a.status ? STATUS_NAME[a.status] ?? a.status : 'no status'}
            {' '}&bull; {a.loops.length ? `in ${a.loops.length} loop${a.loops.length > 1 ? 's' : ''}` : 'in no loop'}
            {a.resources.length > 0 && <> &bull; eased by {a.resources.map((r) => r.label).join(', ')}</>}
          </small>
          {a.quotes.map((q) => (
            <blockquote key={q.id}>« {q.quote_fr} »<small>{SOURCE_NAME[q.source] ?? q.source} &bull; {q.statedBy}</small></blockquote>
          ))}
        </span>
      )}
    </span>
  )
}

function Chip({ item }: { item: TItem }) {
  return <span className="chip" style={{ borderColor: item.colour ?? undefined }} title={item.axes.join(', ')}>{item.label}</span>
}

function LoopCard({ loop, save }: { loop: TLoop; save: (l: string[], t: string, s: string) => Promise<boolean> }) {
  const ids = loop.items.map((i) => i.id)
  return (
    <section className="card pad loop">
      <h3 className="cycle">
        {[...loop.items, loop.items[0]].map((i, n) => (
          <span key={n}>{n > 0 && <b className="arrow">→</b>}<Chip item={i} /></span>
        ))}
      </h3>
      <Why links={loop.why} label="Why is this a loop?" />
      <h4>Resources that touch it</h4>
      {loop.resources.length === 0 && <p className="mini">None found in the graph.</p>}
      {loop.resources.map((r) => (
        <div className="res" key={r.id}><Chip item={r} /><Why links={r.links} /></div>
      ))}
      {loop.roots.length > 0 && <>
        <h4>Childhood roots</h4>
        {loop.roots.map((r, n) => (
          <div className="res" key={n}><span className="chip">{r.subject_label}</span> feeds {r.object_label}<Why links={[r]} /></div>
        ))}
      </>}
      <NoteBox key={loop.note?.date ?? 'none'} loop={ids} note={loop.note} save={save} />
    </section>
  )
}

function Why({ links, label = 'Why?' }: { links: Link[]; label?: string }) {
  const [open, setOpen] = useState(false)
  if (!links.length) return null
  return (
    <div className="why">
      <button className="link" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide' : label}</button>
      {open && links.map((k, n) => (
        <div className="proof" key={n}>
          <b>{k.subject_label} {RELATION_NAME[k.predicate] ?? k.predicate} {k.object_label}</b>
          {k.sentence ? <small>Rule {k.rule}: {k.sentence}</small> : <small>Stated in a source.</small>}
          {k.quotes.map((q) => (
            <blockquote key={q.id}>
              « {q.quote_fr} »{q.quote_en && <em> {q.quote_en}</em>}
              <small>
                {SOURCE_NAME[q.source] ?? q.source} &bull; {q.statedBy} &bull; {STATUS_NAME[q.status] ?? q.status}
                {q.verified === false && <span className="no"> unverified quote</span>}
                {q.review === 'accept' && <span className="ok"> accepted</span>}
              </small>
            </blockquote>
          ))}
        </div>
      ))}
    </div>
  )
}

function NoteBox({ loop, note, save }: {
  loop: string[]; note: WorkNote | null; save: (l: string[], t: string, s: string) => Promise<boolean>
}) {
  const [text, setText] = useState(note?.text ?? '')
  const [status, setStatus] = useState(note?.status ?? 'idea')
  const [busy, setBusy] = useState(false)
  const changed = text.trim() !== (note?.text ?? '') || status !== (note?.status ?? 'idea')
  const send = async () => { setBusy(true); await save(loop, text, status); setBusy(false) }
  return (
    <div className="note">
      <h4>Work note</h4>
      <textarea rows={2} maxLength={2000} value={text} placeholder="What you want to explore with the participant"
        aria-label="Work note" onChange={(e) => setText(e.target.value)} />
      <div className="form">
        <select value={status} aria-label="Status" onChange={(e) => setStatus(e.target.value)}>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <button className="primary" disabled={busy || !changed} onClick={send}>{note && !text.trim() ? 'Remove' : 'Save'}</button>
      </div>
      {note && <small>Saved {note.date}</small>}
    </div>
  )
}

function Orphan({ n, save }: { n: WorkNote; save: (l: string[], t: string, s: string) => Promise<boolean> }) {
  return (
    <div className="entry">
      <b>{n.loop.join(' → ')}</b>
      <p>{n.text}</p>
      <small>{n.status} &bull; {n.date}</small>
      <button className="link" onClick={() => save(n.loop, '', n.status)}>Remove</button>
    </div>
  )
}
