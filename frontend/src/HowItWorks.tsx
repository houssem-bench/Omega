import { useEffect, useState } from 'react'
import { api, Graph, SESSION_NAME, Step, Trace } from './api'

const WHAT: Record<string, string> = {
  'PDF parse': 'Reads the filled questionnaire: 44 questions, 44 answers.',
  'P1 cartography': "The host's prompt P1, word for word.",
  'Pass 2 extraction': 'Our prompt: turns the text into nodes and links (JSON).',
  'P3 participant version': "The host's prompt P3, word for word.",
  'P5 session reading': "The host's prompt P5, word for word.",
  'P4 cartography update': "The host's prompt P4, word for word.",
  'Pass 2 update': 'Our prompt: lists only what changed (JSON).',
  'Owlready2 assert': 'Writes every node and link into the ontology.',
  HermiT: 'Checks for contradictions and sorts nodes into defined classes.',
  'Pellet + SWRL': 'Applies the rules.',
  'SPARQL loops': 'Finds the maintenance loops of 2 to 5 steps.',
  close_world: 'Treats the known "supports" links as complete, to find under-used resources.',
  Centrality: 'Finds the most connected node (networkx).',
  Index: 'Experimental, not a clinical measure.',
}

const saved = (b?: string) => b === 'cached' || b === 'sample'

export const Badge = ({ b }: { b?: string }) =>
  b && b !== 'local' ? <span className={`badge ${b}`}>{b}</span> : null

function pretty(s: string) {
  try { return JSON.stringify(JSON.parse(s), null, 2) } catch { return s }
}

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

  const step = (n: string) => trace.steps.find((s) => s.name === n)
  const name = (id: string) => graph.nodes.find((n) => n.id === id)?.label ?? id
  const rules = step('Pellet + SWRL')?.result
  const sparql = step('SPARQL loops')?.result
  const json = trace.steps.find((s) => s.output)
  const row = (s: Step, i: number) => (
    <li key={i} className={s.ok ? '' : 'bad'}>
      <span className="num">{i + 1}</span>
      <div className="grow"><b>{s.name}</b><small>{s.ok ? WHAT[s.name] : s.result?.error}</small></div>
      <Badge b={s.badge} />
      <span className="ms">{saved(s.badge) ? 'saved' : `${(s.ms / 1000).toFixed(1)} s`}</span>
    </li>
  )

  return (
    <div className="how">
      <section className="card pad">
        <h3>Pipeline: {SESSION_NAME[session]}</h3>
        <ol className="steps">{trace.steps.map(row)}</ol>
        {trace.warnings.length > 0 && (
          <><h4>Warnings</h4><ul>{trace.warnings.map((w) => <li key={w}>{w}</li>)}</ul></>
        )}
      </section>

      <div className="col">
        <section className="card pad">
          <h3>Experimental index <span className="tag">not a clinical measure</span></h3>
          <pre>{trace.formula.split('\n').map((l) => l.trim()).join('\n').trim()}</pre>
          <p className="mini">{Object.entries(trace.weights).map(([k, v]) => `${k} ${v}`).join('  |  ')}</p>
          <table>
            <thead><tr><th>Session</th><th>Load</th><th>Support</th><th>Index</th></tr></thead>
            <tbody>
              {Object.entries(trace.index).map(([s, v]) => v && (
                <tr key={s}><td>{SESSION_NAME[s]}</td><td>{v.load}</td><td>{v.support}</td><td><b>{v.value}</b></td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card pad">
          <h3>SWRL rules and what they found</h3>
          {rules?.rules && Object.entries(rules.rules as Record<string, string>).map(([k, v]) => <pre key={k}>{v}</pre>)}
          {rules?.bindings && Object.entries(rules.bindings as Record<string, string[][]>).map(([p, list]) => (
            <p key={p}><b>{p}</b>: {list.length ? list.map(([a, b]) => `${name(a)} → ${name(b)}`).join('; ') : 'none'}</p>
          ))}
        </section>
        <section className="card pad">
          <h3>SPARQL loop search</h3>
          <p className="mini">First query: which nodes are on a loop. Second: each 3-step loop. The same is run for 2, 4 and 5 steps.</p>
          {sparql?.queries?.map((q: string) => <pre key={q}>{q}</pre>)}
          <table>
            <thead><tr><th>Loop</th><th>Strength</th></tr></thead>
            <tbody>
              {graph.analysis.loops.map((l) => (
                <tr key={l.nodes.join()}><td>{[...l.nodes, l.nodes[0]].map(name).join(' → ')}</td><td>{l.strength}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <div className="col">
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
          <h3>Pass 2 JSON</h3>
          {json
            ? <details><summary>{json.name}</summary><pre className="long">{pretty(json.output!)}</pre></details>
            : <p>None</p>}
        </section>
        <section className="card pad">
          <h3>What is next</h3>
          <ul>
            <li>ROBOT and SSSOM: automatic ontology builds and documented mappings</li>
            <li>Link Emotion to MFOEM, and childhood events to ACESO</li>
            <li>SHACL: check the shape of the data before reasoning</li>
          </ul>
        </section>
      </div>
    </div>
  )
}
