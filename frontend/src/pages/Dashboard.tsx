import { useEffect, useState } from 'react'
import { api } from '../api'
import { Overview, RuleRow, STATUS_NAME } from '../types'

const pct = (x: number | null) => (x === null ? '-' : `${Math.round(100 * x)}%`)

export default function Dashboard() {
  const [d, setD] = useState<Overview | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.dashboard().then(setD).catch((e) => setErr(e.message)) }, [])

  if (err) return <div className="error bar" role="alert">{err}</div>
  if (!d) return <p className="mini">Loading...</p>

  return (
    <div className="dash">
      {d.sample && <div className="error">These answers are hand-written samples. The figures do not measure Claude.</div>}
      <div className="dash-grid">
        <ParticipantCard d={d} />
        <ReviewCard d={d} />
        <OntologyCard d={d} />
        <ConceptsCard d={d} />
        <ExplainCard d={d} />
      </div>
    </div>
  )
}

function Figure({ n, label }: { n: number | string; label: string }) {
  return <div className="figure"><b>{n}</b><small>{label}</small></div>
}

function ParticipantCard({ d }: { d: Overview }) {
  const p = d.participant
  return (
    <section className="card pad">
      <h3>Participant</h3>
      <div className="figures">
        <Figure n={p.sessions} label="sessions" />
        <Figure n={p.items} label="items" />
        <Figure n={p.loops} label="loops" />
        <Figure n={p.inferred} label="inferences" />
      </div>
      <h4>Items by axis</h4>
      <p className="mini">{Object.entries(p.items_by_axis).map(([a, n]) => `${a} ${n}`).join(' • ')}</p>
      <h4>Statements in use, by certainty</h4>
      <p className="mini">{Object.entries(p.statements_by_status).map(([s, n]) => `${STATUS_NAME[s] ?? s} ${n}`).join(' • ')}</p>
    </section>
  )
}

function ReviewCard({ d }: { d: Overview }) {
  const t = d.review.total
  const read = t.accepted + t.bulk + t.rejected + t.corrected
  return (
    <section className="card pad">
      <h3>Review</h3>
      <div className="figures">
        <Figure n={`${read}/${t.statements}`} label="statements decided" />
        <Figure n={t.rejected} label="rejected" />
        <Figure n={t.corrected} label="corrected" />
        <Figure n={d.review.added} label="added" />
      </div>
      <h4>Kept when read</h4>
      <table className="small-table">
        <tbody>
          {d.review.kept_when_read.map((r) => (
            <tr key={r.certainty}><td>{STATUS_NAME[r.certainty] ?? r.certainty}</td><td>{pct(r.rate)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="mini">Accepted one by one, out of those decided one by one. Bulk accepts are left out.</p>
    </section>
  )
}

function OntologyCard({ d }: { d: Overview }) {
  const o = d.ontology
  return (
    <section className="card pad">
      <h3>Ontology</h3>
      <div className="figures">
        <Figure n={`${o.mapped}/${o.classes}`} label="classes placed in BFO" />
        <Figure n={o.conflicts.length} label="forbidden pairs on an item" />
      </div>
      <p className="mini">Left open: {o.left_open.join(', ')}.</p>
      <p className="mini">BFO forbids {o.forbidden_pairs} cross-axis pairs on one item.</p>
      {o.conflicts.map((c) => <p className="no" key={c.item + c.pair.join()}>{c.label}: {c.pair.join(' + ')}</p>)}
    </section>
  )
}

function ConceptsCard({ d }: { d: Overview }) {
  const c = d.concepts
  return (
    <section className="card pad">
      <h3>New concepts</h3>
      <div className="figures">
        <Figure n={c.pending} label="waiting" />
        <Figure n={c.map} label="mapped" />
        <Figure n={c.child} label="proposed as a child" />
        <Figure n={c.reject} label="rejected" />
      </div>
    </section>
  )
}

function ExplainCard({ d }: { d: Overview }) {
  const x = d.explainability
  const row = (r: RuleRow) => (
    <tr key={r.rule} className={r.made || r.kept ? '' : 'idle'}>
      <td title={r.sentence}><b>{r.rule}</b> <small>{r.sentence}</small></td>
      <td>{r.made}</td><td>{r.kept}</td><td className={r.lose_support ? 'no' : ''}>{r.lose_support}</td><td>{r.fully_quoted}</td>
    </tr>
  )
  return (
    <section className="card pad wide">
      <h3>Explainability</h3>
      <p className="mini">
        Each conclusion of the reasoner, by the rule that made it. "Lose a support" counts those that rest on a statement
        rejected or corrected in review. "Fully quoted" counts those whose whole chain ends on quotes found in a document.
      </p>
      <table className="results-table">
        <thead><tr><th>Rule</th><th>Made</th><th>Kept after review</th><th>Lose a support</th><th>Fully quoted</th></tr></thead>
        <tbody>
          {x.rules.map(row)}
          <tr className="sum"><td>All</td><td>{x.total.made}</td><td>{x.total.kept}</td><td>{x.total.lose_support}</td><td>{x.total.fully_quoted}</td></tr>
        </tbody>
      </table>
    </section>
  )
}
