import { COLORS, Graph, RELATION_NAME, SESSION_NAME, SOURCE_NAME, STATUS_NAME } from './api'
import Icon from './Icon'

type Label = (id: string) => string

export function Gauge({ v }: { v: number }) {
  const c = 2 * Math.PI * 24
  return (
    <svg className="gauge" width="64" height="64" viewBox="0 0 64 64" role="img" aria-label={`Experimental index ${v} out of 100`}>
      <circle cx="32" cy="32" r="24" fill="none" stroke="#e3def4" strokeWidth="5" />
      <circle cx="32" cy="32" r="24" fill="none" stroke="#3a1196" strokeWidth="5" strokeLinecap="round"
        strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 32 32)" style={{ transition: 'stroke-dasharray 1s' }} />
      <text x="32" y="38" textAnchor="middle">{v}</text>
    </svg>
  )
}

export function Insight(x: {
  icon: string; color: string; title: string; body: string; action: string
  disabled: boolean; onClick: () => void; next?: () => void
}) {
  return (
    <div className="insight">
      <div className="t" style={{ color: x.color }}>
        <span style={{ background: x.color + '18' }}><Icon n={x.icon} s={15} /></span>{x.title}
      </div>
      <p>{x.body}</p>
      <div>
        <button disabled={x.disabled} onClick={x.onClick}>{x.action}</button>
        {x.next && <button onClick={x.next}>Next loop</button>}
      </div>
    </div>
  )
}

export function DiffBox({ g, label, from, to, onClose }: {
  g: Graph; label: Label; from?: number; to?: number; onClose: () => void
}) {
  const d = g.diff!
  const loops = (xs: string[][]) => xs.map((x) => x.map(label).join(' → '))
  const links = (xs: { source_id: string; relation: string; target_id: string }[]) =>
    xs.map((l) => `${label(l.source_id)} ${RELATION_NAME[l.relation]} ${label(l.target_id)}`)
  const part = (title: string, cls: string, items: string[]) => items.length > 0 && (
    <div className={`part ${cls}`}><b>{title}</b><ul>{items.map((i) => <li key={i}>{i}</li>)}</ul></div>
  )
  return (
    <div className="diff">
      <div className="dh">
        <b>What changed</b>
        {from !== undefined && <span>index {from} → {to}</span>}
        <button onClick={onClose} aria-label="Close"><Icon n="close" s={14} /></button>
      </div>
      {part('Added', 'add', [...d.nodes.added.map((n) => n.label), ...links(d.links.added)])}
      {part('Strengthened', 'add', [...d.nodes.strengthened.map((n) => n.label), ...links(d.links.strengthened)])}
      {part('Weakened', 'weak', [...d.nodes.weakened.map((n) => n.label), ...links(d.links.weakened)])}
      {part('Removed', 'weak', [...d.nodes.removed.map((n) => n.label), ...links(d.links.removed)])}
      {part('Loops weakened', 'weak', loops(d.loops.weakened))}
      {part('Loops strengthened', 'add', loops(d.loops.strengthened))}
      {part('Loops formed', 'add', loops(d.loops.formed))}
      {part('Loops broken', 'weak', loops(d.loops.broken))}
    </div>
  )
}

export function Drawer({ g, id, label, onClose }: { g: Graph; id: string; label: Label; onClose: () => void }) {
  const n = g.nodes.find((x) => x.id === id)
  if (!n) return null
  return (
    <div className="drawer">
      <div className="dh">
        <i style={{ background: COLORS[n.category] }} /><b>{n.label}</b>
        <button onClick={onClose} aria-label="Close"><Icon n="close" s={14} /></button>
      </div>
      <p className="mini">
        {n.category} &bull; {STATUS_NAME[n.status]} &bull; strength {n.strength}/3<br />
        Levels: {n.levels.join(', ')} &bull; first seen: {SESSION_NAME[n.first_session]}
        {g.analysis.somatic.includes(id) && <><br />Classified by HermiT as SomaticSymptom (a body symptom)</>}
      </p>
      {n.evidence.map((e, i) => (
        <blockquote key={i}>
          « {e.fr} »<em>{e.en}</em>
          <small>
            {SOURCE_NAME[e.source] ?? e.source}{' '}
            {e.verified ? <span className="ok">quote checked</span> : <span className="no">unverified quote</span>}
          </small>
        </blockquote>
      ))}
      <b className="mini">Links</b>
      <ul>
        {g.links.filter((l) => l.source_id === id || l.target_id === id).map((l, i) => (
          <li key={i}>
            {label(l.source_id)} <i>{RELATION_NAME[l.relation]}</i> {label(l.target_id)}
            <small>{l.strength}/3, {STATUS_NAME[l.status]}, {SOURCE_NAME[l.source]}</small>
          </li>
        ))}
      </ul>
    </div>
  )
}
