import Icon from './Icon'
import { BAND_NAME, Changed, colourOf, Fact, Graph, RELATION_NAME, SESSION_NAME, SOURCE_NAME, Statement, STATUS_NAME, when } from './types'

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

/** A fact in words: "Poor sleep causes Fatigue". */
export const say = (f: Fact, label: Label) =>
  `${label(f.subject)} ${f.predicate === 'type' && f.object === 'Event' ? 'is an' : RELATION_NAME[f.predicate] ?? f.predicate + ':'} ${BAND_NAME[f.object] ?? label(f.object)}`

export function DiffBox({ g, label, from, to, onClose }: {
  g: Graph; label: Label; from?: number; to?: number; onClose: () => void
}) {
  const d = g.diff!
  const loops = (xs: string[][]) => xs.map((x) => x.map(label).join(' → '))
  const items = (xs: Changed[]) => xs.map((i) => (i.why ? `${i.label} (${i.why})` : i.label))
  const links = (xs: Fact[]) => xs.map((f) => say(f, label))
  const part = (title: string, cls: string, list: string[]) => list.length > 0 && (
    <div className={`part ${cls}`}><b>{title}</b><ul>{list.map((i) => <li key={i}>{i}</li>)}</ul></div>
  )
  return (
    <div className="diff">
      <div className="dh">
        <b>What changed</b>
        {from !== undefined && <span>index {from} → {to}</span>}
        <button onClick={onClose} aria-label="Close"><Icon n="close" s={14} /></button>
      </div>
      {part('Added', 'add', items(d.items.added))}
      {part('Strengthened', 'add', items(d.items.strengthened))}
      {part('Weakened', 'weak', items(d.items.weakened))}
      {part('Removed', 'weak', items(d.items.removed))}
      {part('Loops weakened', 'weak', loops(d.loops.weakened))}
      {part('Loops broken', 'weak', loops(d.loops.broken))}
      {part('Loops strengthened', 'add', loops(d.loops.strengthened))}
      {part('Loops formed', 'add', loops(d.loops.formed))}
      {part('New links', 'add', links(d.links.added))}
      {part('Links withdrawn', 'weak', links(d.links.withdrawn))}
    </div>
  )
}

const CHAIN = ['causesIndirectly', 'before', 'after'] // many and obvious, so folded away

export function Drawer({ g, id, label, onClose }: { g: Graph; id: string; label: Label; onClose: () => void }) {
  const n = g.nodes.find((x) => x.id === id)
  if (!n) return null
  const mine = g.statements.filter((s) => s.subject === id || s.object === id)
  const own = mine.filter((s) => s.statedBy !== 'reasoner')
  const asserted = [...own.filter((s) => s.inUse), ...own.filter((s) => !s.inUse)]
  const inferred = mine.filter((s) => s.statedBy === 'reasoner' && !CHAIN.includes(s.predicate))
  const chain = mine.filter((s) => s.statedBy === 'reasoner' && CHAIN.includes(s.predicate))
  const byId = new Map(g.statements.map((s) => [s.id, s]))
  const values = Object.entries(n.values).map(([k, v]) => `${k}: ${v}`).join(' • ')
  const place = n.kind === 'Event' ? when(n)
    : n.period ? `started in ${n.period}${n.band ? ` (${BAND_NAME[n.band]})` : ''}` : 'no period (not led to by a dated event)'
  const card = (s: Statement) => (
    <div key={s.id} className={s.inUse ? 'st' : 'st off'}>
      <b>{say(s, label)}</b>
      {s.quote_fr && <>« {s.quote_fr} »<em>{s.quote_en}</em></>}
      <small>
        {s.statedBy} &bull; {STATUS_NAME[s.status]}{s.rule && <> &bull; rule {s.rule}</>} &bull; {SOURCE_NAME[s.source] ?? s.source}
        {s.date && <> &bull; {s.date}</>}{' '}
        {s.verified === true && <span className="ok">quote checked</span>}
        {s.verified === false && <span className="no">unverified quote</span>}
      </small>
      {s.note && <small className="no">{s.note}</small>}
      {s.derivedFrom.length > 0 && (
        <small>from: {s.derivedFrom.map((d) => byId.get(d)).filter(Boolean).map((x) => say(x!, label)).join('; ')}</small>
      )}
    </div>
  )
  return (
    <div className="drawer">
      <div className="dh">
        {colourOf(g.schema, n).map((c) => <i key={c} style={{ background: c }} />)}<b>{n.label}</b>
        <button onClick={onClose} aria-label="Close"><Icon n="close" s={14} /></button>
      </div>
      <p className="mini">
        {n.classes.join(' + ')} &bull; first seen: {SESSION_NAME[n.session]}<br />{place}
        {values && <><br />{values}</>}
        {(n.resource || n.highBurden || n.inLoop) && (
          <><br />{[n.resource && 'Resource', n.highBurden && 'HighBurden', n.inLoop && 'InLoop'].filter(Boolean).join(', ')} (worked out by the reasoners)</>
        )}
      </p>
      {asserted.map(card)}
      {inferred.length > 0 && <b className="mini">Inferred</b>}
      {inferred.map(card)}
      {chain.length > 0 && <details><summary>{chain.length} more: order and indirect causes</summary>{chain.map(card)}</details>}
    </div>
  )
}
