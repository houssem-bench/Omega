import { useEffect, useState } from 'react'
import { api } from '../api'
import { ReviewRow, ReviewSummary, STATUS_NAME } from '../types'

const share = (part: number, of: number) => (of ? `${Math.round((100 * part) / of)}%` : '-')

export default function Results() {
  const [r, setR] = useState<ReviewSummary | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.results().then(setR).catch((e) => setErr(e.message)) }, [])

  const table = (title: string, rows: ReviewRow[], label: (n: string) => string) => (
    <table>
      <thead>
        <tr><th>{title}</th><th>Statements</th><th>Accepted</th><th>In bulk</th><th>Rejected</th><th>Corrected</th>
          <th>Left</th><th title="Accepted one by one, out of those decided one by one">Kept when read</th></tr>
      </thead>
      <tbody>
        {rows.map((x) => (
          <tr key={x.name}>
            <td>{label(x.name)}</td><td>{x.statements}</td><td>{x.accepted}</td><td>{x.bulk}</td>
            <td>{x.rejected}</td><td>{x.corrected}</td><td>{x.pending}</td>
            <td>{share(x.accepted, x.accepted + x.rejected + x.corrected)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )

  return (
    <section className="card pad results">
      <h3>Review results</h3>
      {err && <div className="error" role="alert">{err}</div>}
      {r?.sample && <div className="error">These answers are hand-written samples. The figures do not measure Claude.</div>}
      {r && table('Document', [...r.by_document, r.total], (n) => n)}
      {r && table('Certainty', r.by_certainty, (n) => STATUS_NAME[n] ?? n)}
      {r && r.added > 0 && <p className="mini">Facts the extraction missed, added by the practitioner: {r.added}</p>}
      <p className="mini">"Kept when read" leaves out bulk accepts, which may not have been read one by one.</p>
      {r && <a className="primary" href={api.exportUrl} download>Export CSV</a>}
    </section>
  )
}
