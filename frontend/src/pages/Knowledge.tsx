import { useEffect, useState } from 'react'
import { api } from '../api'
import { Knowledge as Data, STATUS_NAME } from '../types'

const TABS = ['Classes', 'Relations', 'Value lists', 'Rules'] as const

export default function Knowledge() {
  const [k, setK] = useState<Data | null>(null)
  const [tab, setTab] = useState<(typeof TABS)[number]>('Classes')
  const [err, setErr] = useState('')
  useEffect(() => { api.knowledge().then(setK).catch((e) => setErr(e.message)) }, [])

  if (err) return <div className="error bar" role="alert">{err}</div>
  if (!k) return <p className="mini">Loading...</p>

  const items = (xs: string[]) => xs.length > 0
    ? <small className="used">{xs.join(', ')}</small>
    : <small>Not used for this participant</small>

  return (
    <div className="know">
      <div className="pills">
        {TABS.map((t) => <button key={t} className={t === tab ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>)}
      </div>

      {tab === 'Classes' && (
        <>
          <div className="axes">
            {k.axes.map((a) => (
              <section className="card pad" key={a.id} style={{ borderTop: `3px solid ${a.colour}` }}>
                <h3>{a.name}</h3>
                {a.classes.map((c) => (
                  <div className="entry" key={c.name}>
                    <b>{c.name}</b>
                    <p>{c.definition}</p>
                    {c.alignment && <p className="align">{c.alignment.term} ({c.alignment.kind})</p>}
                    {items(c.items)}
                  </div>
                ))}
              </section>
            ))}
          </div>
          <section className="card pad">
            <h3>Classes worked out by the reasoner</h3>
            {k.defined.map((d) => <div className="entry" key={d.name}><b>{d.name}</b><p>{d.definition}</p>{items(d.items)}</div>)}
          </section>
        </>
      )}

      {tab === 'Relations' && (
        <section className="card pad">
          <table>
            <thead><tr><th>Relation</th><th>From</th><th>To</th><th>Meaning</th><th>Set by</th></tr></thead>
            <tbody>
              {k.relations.map((r) => (
                <tr key={r.name}><td><b>{r.name}</b></td><td>{r.from}</td><td>{r.to}</td><td>{r.meaning}</td>
                  <td>{r.inferred ? 'the reasoner' : 'the sources'}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {tab === 'Value lists' && (
        <section className="card pad">
          {Object.entries(k.values).map(([name, values]) => (
            <div className="entry" key={name}><b>{name}</b><p>{values.join(' • ')}</p></div>
          ))}
        </section>
      )}

      {tab === 'Rules' && (
        <section className="card pad">
          {k.rules.map((r) => (
            <div className="entry" key={r.id}>
              <b>{r.id}</b> {r.sentence}
              <small>{r.cap === 'inherit' ? 'As certain as its weakest source' : `At most: ${STATUS_NAME[r.cap]}`}</small>
              <details><summary>Rule text</summary><code>{r.swrl}</code></details>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
