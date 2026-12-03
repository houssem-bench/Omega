import { useEffect, useState } from 'react'
import { api } from './api'
import { say } from './Panels'
import { Graph, SESSION_NAME, SOURCE_NAME, STATUS_NAME, Statement, Step, Trace } from './types'

const WHAT: Record<string, string> = {
  'PDF parse': 'Reads the filled questionnaire: 44 questions, 44 answers.',
  'P1 cartography': "The host's prompt P1, word for word.",
  'Pass 2 extraction': 'Our prompt: turns the text into statements.',
  'P3 participant version': "The host's prompt P3, word for word.",
  'P5 session reading': "The host's prompt P5, word for word.",
  'P4 cartography update': "The host's prompt P4, word for word.",
  'Pass 2 update': 'Our prompt: lists only what is new or changed.',
  'Assert triples': 'Writes every fact in use into a fresh ontology.',
  'SHACL: asserted': 'Checks the shape of the data before reasoning.',
  HermiT: 'Checks for contradictions and works out Resource and HighBurden. No rules loaded yet.',
  'Pellet + shared rules': 'Loads the 22 shared rules and applies them.',
  'Reasoner statements': 'Turns every inferred fact into a statement with its rule, origin and status.',
  'SPARQL loops': 'Finds the maintenance loops of 2 to 5 steps.',
  close_world: 'Treats the known "eases" links as complete, to find under-used resources.',
  Centrality: 'Finds the most connected item (networkx).',
  'SHACL: with inferred': 'Checks the shape again, inferred statements included.',
  Index: 'Experimental, not a clinical measure.',
  'Save SQLite': 'Saves the ontology of this session to one file.',
}
const saved = (b?: string) => b === 'cached' || b === 'sample'

export const Badge = ({ b }: { b?: string }) =>
  b && b !== 'local' ? <span className={`badge ${b}`}>{b}</span> : null

export default function HowItWorks({ session, graph }: { session: string; graph: Graph }) {
  const [trace, setTrace] = useState<Trace | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    let on = true
    setErr('')
    api.trace(session).then((t) => { if (on) setTrace(t) }).catch((e) => { if (on) setErr(e.message) })
    return () => { on = false }
  }, [session])

  if (err) return <div className="card pad error">{err}</div>
  if (!trace) return <div className="card pad">Loading...</div>

  const step = (n: string) => trace.steps.find((s) => s.name === n)?.result
  const label = (id: string) => graph.nodes.find((n) => n.id === id)?.label ?? id
  const list = (xs?: string[]) => (xs?.length ? xs.map(label).join(', ') : 'none')
  const hermit = step('HermiT')
  const fired = (step('Reasoner statements')?.fired ?? []) as any[]
  const sparql = step('SPARQL loops')
  const fresh = trace.statements.filter((s) => s.session === session)
  const row = (s: Step, i: number) => (
    <li key={i} className={s.ok ? '' : 'bad'}>
      <span className="num">{i + 1}</span>
      <div className="grow"><b>{s.name}</b><small>{s.ok ? WHAT[s.name] : s.result?.error}</small></div>
      <Badge b={s.badge} />
      <span className="ms">{saved(s.badge) ? 'saved' : `${(s.ms / 1000).toFixed(1)} s`}</span>
    </li>
  )
  const shacl = (name: string) => {
    const r = step(name)
    return r && !r.error && (
      <p key={name}>
        <b>{name}</b>: {r.conforms ? <span className="ok">passes</span> : <span className="no">fails</span>}, {r.statements_checked} statements
        {r.violations.map((v: any) => <small key={v.node + v.message} className="no">{v.node}: {v.message}</small>)}
      </p>
    )
  }

  return (
    <div className="how">
      <section className="card pad">
        <h3>Pipeline: {SESSION_NAME[session]}</h3>
        <ol className="steps">{trace.steps.map(row)}</ol>
      </section>

      <div className="col">
        <section className="card pad">
          <h3>Shared rules that fired</h3>
          <p className="mini">Status = the weaker of the weakest support and the rule's cap. Click a rule to see what it found.</p>
          {fired.filter((f) => f.count).map((f) => (
            <details key={f.id}>
              <summary>{f.id} <span className="tag">{f.cap === 'inherit' ? 'inherit' : `cap: ${STATUS_NAME[f.cap]}`}</span> <small className="inline">{f.count} found</small></summary>
              <pre>{f.swrl}</pre>
              <ul className="found">
                {f.results.map((r: Statement & { bindings: Record<string, string> }) => (
                  <li key={r.id}>
                    {say(r, label)} <small className="inline">{STATUS_NAME[r.status]}, from {r.derivedFrom.join(', ')}</small>
                    {Object.keys(r.bindings).length > 0 && <small>{Object.entries(r.bindings).map(([k, v]) => `?${k} = ${label(v)}`).join(', ')}</small>}
                  </li>
                ))}
              </ul>
            </details>
          ))}
          <p className="mini">Did not fire here: {fired.filter((f) => !f.count).map((f) => f.id).join(', ') || 'none'}</p>
        </section>
        <section className="card pad">
          <h3>SPARQL loop search</h3>
          <p className="mini">First query: which items are on a loop. Second: each 3-step loop. The same is run for 2, 4 and 5 steps.</p>
          {sparql?.queries?.map((q: string) => <pre key={q}>{q}</pre>)}
          <table>
            <thead><tr><th>Loop</th><th>Strength</th></tr></thead>
            <tbody>
              {graph.analysis.loops.map((l) => (
                <tr key={l.nodes.join()}><td>{[...l.nodes, l.nodes[0]].map(label).join(' → ')}</td><td>{l.strength}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card pad">
          <h3>Experimental index <span className="tag">not a clinical measure</span></h3>
          <pre>{trace.formula.split('\n').map((l) => l.trim()).join('\n').trim()}</pre>
          <p className="mini">Status weights: {Object.entries(trace.weights).map(([k, v]) => `${STATUS_NAME[k]} ${v}`).join(', ')}</p>
          <table>
            <thead><tr><th>Session</th><th>Load</th><th>Relief</th><th>Index</th></tr></thead>
            <tbody>
              {Object.entries(trace.index).map(([s, v]) => v && (
                <tr key={s}><td>{SESSION_NAME[s]}</td><td>{v.load}</td><td>{v.relief}</td><td><b>{v.value}</b></td></tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <div className="col">
        <section className="card pad">
          <h3>SHACL and HermiT</h3>
          {shacl('SHACL: asserted')}
          {shacl('SHACL: with inferred')}
          <p><b>HermiT</b>: {hermit?.consistent ? <span className="ok">no contradiction</span> : <span className="no">{hermit?.error ?? 'contradiction found'}</span>}</p>
          <p className="mini">Resource: {list(hermit?.Resource)}<br />HighBurden: {list(hermit?.HighBurden)}</p>
        </section>
        <section className="card pad">
          <h3>Exact prompts sent</h3>
          {trace.steps.filter((s) => s.prompt).map((s) => (
            <details key={s.name}>
              <summary>{s.name} <Badge b={s.badge} /></summary>
              {s.note && <p className="mini">{s.note}</p>}
              <p className="mini">Model: {s.model}</p>
              <pre className="long">{s.prompt}</pre>
            </details>
          ))}
        </section>
        <section className="card pad">
          <h3>Pass 2 statements</h3>
          <details>
            <summary>{fresh.length} new in this session</summary>
            <div className="long scroll">
              {fresh.map((s) => (
                <p key={s.id} className="mini">
                  <b>{say(s, label)}</b><br />« {s.quote_fr} »<br />
                  {s.statedBy}, {STATUS_NAME[s.status]}, {SOURCE_NAME[s.source]}, {s.verified ? 'quote checked' : 'unverified quote'}
                </p>
              ))}
            </div>
          </details>
          <p className="mini">Rejected: {trace.rejected.length || 'none'}</p>
          {trace.rejected.map((r, i) => <p key={i} className="mini no">{r.reason}: {JSON.stringify(r.raw)}</p>)}
        </section>
        <section className="card pad">
          <h3>What is next</h3>
          <ul>
            <li>Scales and the participant journal as new sources</li>
            <li>Align Feeling with MFOEM, and childhood events with ACESO, using ROBOT and SSSOM</li>
            <li>P2 (points to work on) and the AI assistant</li>
          </ul>
        </section>
      </div>
    </div>
  )
}
