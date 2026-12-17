import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { api } from './api'
import GraphView from './GraphView'
import HowItWorks, { Badge } from './HowItWorks'
import Icon from './Icon'
import { DiffBox, Drawer, Gauge, Insight } from './Panels'
import { SECTIONS } from './sections'
import { Carto, day, EVENT_COLOUR, Graph, Person, PersonVersion, SESSION_NAME, StreamEvent, when } from './types'

const NAV = [
  ['home', 'Dashboard'], ['user', 'Participants'], ['pulse', 'Monitoring'], ['book', 'Knowledge'],
  ['check', 'Treatments'], ['doc', 'Documents'], ['bell', 'Alerts'], ['gear', 'Settings'],
]
const EVENT_COLORS = ['#e0359b', '#f0802a', '#6b6794']
const NOT_HERE = 'Not part of this demo'
type Row = { step: string; chars?: number; badge?: string; ms?: number; done: boolean; ok: boolean }

export default function App() {
  const [tab, setTab] = useState<'participant' | 'how'>('participant')
  const [p, setP] = useState<Person | null>(null)
  const [session, setSession] = useState('')
  const [section, setSection] = useState('Participants')
  const [version_, setVersion] = useState(0) // bumped when a review changes the graph
  const [graph, setGraph] = useState<Graph | null>(null)
  const [carto, setCarto] = useState<Carto | null>(null)
  const [pv, setPv] = useState<PersonVersion | null>(null)
  const [err, setErr] = useState('')
  const [mode, setMode] = useState<'2d' | '3d'>('3d')
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const [picked, setPicked] = useState<string | null>(null)
  const [path, setPath] = useState<string[]>([])
  const [loopAt, setLoopAt] = useState(0)
  const [diffOpen, setDiffOpen] = useState(false)
  const [text, setText] = useState<'expert' | 'reading' | 'participant'>('expert')
  const [rows, setRows] = useState<Row[] | null>(null)
  const [runErr, setRunErr] = useState('')
  const file = useRef<HTMLInputElement>(null)

  const refresh = useCallback(async (want?: string) => {
    try {
      const who = await api.person()
      const version = await api.personVersion()
      setP(who)
      setPv(version)
      setSession(want ?? who.sessions[who.sessions.length - 1])
      setErr('')
    } catch (e: any) { setErr(e.message) }
  }, [])
  useEffect(() => { refresh() }, [refresh])

  useEffect(() => {
    if (!session) return
    let on = true
    Promise.all([api.graph(session), api.carto(session)])
      .then(([g, c]) => {
        if (!on) return
        setGraph(g)
        setCarto(c)
        setPath([])
        setLoopAt(0)
        setPicked(null)
      })
      .catch((e) => { if (on) setErr(e.message) })
    return () => { on = false }
  }, [session, version_])

  const changed = useCallback(() => {
    setVersion((v) => v + 1)
    refresh(session)
  }, [refresh, session])

  const no3D = useCallback(() => setMode('2d'), [])
  const label = useCallback((id: string) => graph?.nodes.find((n) => n.id === id)?.label ?? id, [graph])
  const node = useMemo(() => graph?.nodes.find((n) => n.id === picked), [graph, picked])

  function choose(s: string) {
    setSession(s)
    setDiffOpen(s !== 'initial')
  }

  function toggle(key: string) {
    setHidden((old) => {
      const next = new Set(old)
      if (!next.delete(key)) next.add(key)
      return next
    })
  }

  async function upload(f: File) {
    setRunErr('')
    setRows([])
    const on = (e: StreamEvent) => setRows((old) => {
      if (!e.step || !old) return old
      const was = old.find((r) => r.step === e.step)
      const row: Row = {
        step: e.step, chars: e.chars ?? was?.chars, badge: e.badge, ms: e.ms,
        done: e.type === 'done', ok: e.ok ?? true,
      }
      return was ? old.map((r) => (r === was ? row : r)) : [...old, row]
    })
    try {
      const s = await api.addSession(f, on)
      await refresh(s)
      setRows(null)
      setTab('participant')
      setDiffOpen(true)
    } catch (e: any) { setRunErr(e.message || 'The session could not be added.') }
  }

  async function reset() {
    try {
      await api.reset()
      setDiffOpen(false)
      await refresh()
    } catch (e: any) { setErr(e.message) }
  }

  if (err && (!p || !graph || !carto)) {
    return (
      <div className="fatal">
        <h2>The demo is not ready</h2>
        <p>{err}</p>
        <button className="primary" onClick={() => location.reload()}>Try again</button>
      </div>
    )
  }
  if (!p || !graph || !carto) return <div className="fatal"><p>Loading...</p></div>

  const Page = SECTIONS[section]
  const shown = graph.session
  const idx = graph.analysis.index
  const before = p.sessions[p.sessions.indexOf(shown) - 1]
  const prevIdx = before ? p.index[before] : null
  const loops = graph.analysis.loops
  const loop = loops[loopAt]
  const unused = graph.analysis.under_used
  const recent = p.events.filter((e) => e.age !== null).slice(-3).reverse()
  const central = graph.analysis.central
  const body = text === 'expert' ? carto.cartography : text === 'reading' ? carto.reading : pv?.text
  const bodyBadge = text === 'expert' ? carto.badges['P1 cartography'] ?? carto.badges['P4 cartography update']
    : text === 'reading' ? carto.badges['P5 session reading'] : pv?.badges['P3 participant version']

  function nextLoop() {
    const n = (loopAt + 1) % loops.length
    setLoopAt(n)
    if (path.length) setPath(loops[n].nodes)
  }

  return (
    <div className="app">
      <aside className="nav">
        <div className="logo"><span className="omega">Ω</span><span>OMEGA<small>HUMAN</small></span></div>
        <nav>
          {NAV.map(([i, t]) => (
            <button key={t} className={t === section ? 'on' : ''} disabled={t !== 'Participants' && !SECTIONS[t]}
              title={t === 'Participants' || SECTIONS[t] ? '' : NOT_HERE}
              onClick={() => { setSection(t); setTab('participant') }}><Icon n={i} />{t}</button>
          ))}
        </nav>
        <div className="me"><span className="avatar">{p.practitioner.initials}</span><span>{p.practitioner.name}<small>{p.practitioner.role}</small></span></div>
        <div className="dark" title={NOT_HERE}><Icon n="moon" s={15} />Dark mode<i /></div>
      </aside>

      <div className="main">
        <div className="ribbon">Fictional demo data. No real participant. Not a diagnosis.</div>
        <header>
          <div className="who"><h1>{p.name}</h1><small>{p.age} years &bull; {p.code}</small></div>
          <div className="tabs">
            {!Page && <>
            <button className={tab === 'participant' ? 'on' : ''} onClick={() => setTab('participant')}>Participant</button>
            <button className={tab === 'how' ? 'on' : ''} onClick={() => setTab('how')}>How it works</button>
            {['Summary', 'Treatments', 'Follow-up', 'Documents'].map((t) => <button key={t} disabled title={NOT_HERE}>{t}</button>)}
            </>}
          </div>
          <div className="right">
            <Icon n="search" /><Icon n="bell" /><span className="avatar">{p.practitioner.initials}</span>
            <span>{p.practitioner.name}<small>{p.practitioner.role}</small></span>
          </div>
        </header>
        {p.warning && <div className="error bar" role="alert">{p.warning}</div>}
        {err && <div className="error bar">{err}<button onClick={() => setErr('')} aria-label="Close"><Icon n="close" s={14} /></button></div>}

        {Page && <Page person={p} onChanged={changed} />}
        {!Page && tab === 'how' && <HowItWorks session={shown} graph={graph} />}
        {!Page && tab === 'participant' && (
          <>
            <div className="grid">
              <div className="col left">
                <section className="card pad">
                  <h3>Participant overview</h3>
                  <dl>
                    <dt>Central-core hypothesis</dt><dd className="core">{graph.central_core}</dd>
                    <dt>Symptom onset</dt><dd>{p.symptom_onset}</dd>
                    <dt>Last session</dt><dd>{day(p.last_session)}</dd>
                    <dt>Experimental index</dt>
                  </dl>
                  <div className="gaugeRow">
                    <Gauge v={idx?.value ?? 0} />
                    <div>
                      /100
                      {prevIdx && idx && <span className={idx.value <= prevIdx.value ? 'down' : 'up'}>{prevIdx.value} → {idx.value}</span>}
                      <small>Experimental, not a clinical measure</small>
                    </div>
                  </div>
                </section>
                <section className="card pad timeline">
                  <h3>Timeline</h3>
                  <ul>
                    {p.events.map((e) => (
                      <li key={e.id}><i style={{ background: EVENT_COLOUR }} /><b>{e.label}</b><small>{when(e)}</small></li>
                    ))}
                    {p.sessions.map((s) => (
                      <li key={s}>
                        <i style={{ background: '#3a1196' }} />
                        <button className={s === shown ? 'link on' : 'link'} onClick={() => choose(s)}>{SESSION_NAME[s]}</button>
                        <small>{day(p.dates[s])} &bull; index {p.index[s]?.value}</small>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>

              <section className="card centre">
                <div className="head">
                  <h3>Dynamic participant cartography</h3>
                  <div className="pills">
                    {p.sessions.map((s) => <button key={s} className={s === shown ? 'on' : ''} onClick={() => choose(s)}>{SESSION_NAME[s]}</button>)}
                  </div>
                  <div className="pills">
                    <button className={mode === '2d' ? 'on' : ''} onClick={() => setMode('2d')}>2D</button>
                    <button className={mode === '3d' ? 'on' : ''} onClick={() => setMode('3d')}>3D</button>
                  </div>
                </div>
                <div className="legend">
                  {[...graph.schema.axes.map((x) => [x.id, x.name, x.colour]), ['Event', 'Events', EVENT_COLOUR]].map(([key, t, colour]) => (
                    <button key={key} className={hidden.has(key) ? 'off' : ''} title="Show or hide" onClick={() => toggle(key)}>
                      <i style={{ background: colour }} />{t}
                    </button>
                  ))}
                  <button className={hidden.has('Inferred') ? 'off' : ''} title="Show or hide" onClick={() => toggle('Inferred')}>
                    <u />Inferred
                  </button>
                  <span className="key"><i className="ring" />Resource</span>
                  <span className="key"><i className="faded" />Faded = hypothesis or uncertain</span>
                </div>
                <div className={diffOpen && graph.diff ? "stage withdiff" : "stage"}>
                  <GraphView graph={graph} mode={mode} hidden={hidden} path={path} showDiff={diffOpen} onSelect={setPicked} onNo3D={no3D} />
                  {path.length > 0 && <button className="clear" onClick={() => setPath([])}>Show everything</button>}
                  {diffOpen && graph.diff && (
                    <DiffBox g={graph} label={label} from={prevIdx?.value} to={idx?.value} onClose={() => setDiffOpen(false)} />
                  )}
                  {node && <Drawer g={graph} id={node.id} label={label} onClose={() => setPicked(null)} />}
                </div>
                <div className="hint"><Icon n="hand" s={15} />Drag to rotate &bull; Scroll to zoom &bull; Click a node for details</div>
                <div className="insights">
                  <h3>Automatic insights</h3>
                  <div className="three">
                    <Insight icon="star" color="#4a1fa8" title="Central item" action="See it" disabled={!central}
                      onClick={() => central && setPicked(central.item)}
                      body={central ? `${label(central.item)} is the most central item, linked to ${central.neighbours} others by causes.` : 'Not available'} />
                    <Insight icon="loop" color="#e0359b" action="Show it" disabled={!loop}
                      title={`Critical loop detected${loops.length > 1 ? ` (${loopAt + 1}/${loops.length})` : ''}`}
                      onClick={() => loop && setPath(loop.nodes)} next={loops.length > 1 ? nextLoop : undefined}
                      body={loop ? [...loop.nodes, loop.nodes[0]].map(label).join(' → ') : 'No maintenance loop found.'} />
                    <Insight icon="leaf" color="#3f9d45" title="Under-used resource" action="See it" disabled={!unused.length}
                      onClick={() => unused.length && setPicked(unused[0])}
                      body={unused.length ? `${unused.map(label).join(' and ')}: eases at most one item.` : 'None: every resource eases at least two items.'} />
                  </div>
                </div>
              </section>

              <section className="card carto">
                <div className="head">
                  <h3>Cartography</h3><Badge b={bodyBadge} />
                  <select value={shown} onChange={(e) => choose(e.target.value)} aria-label="Session">
                    {p.sessions.map((s) => <option key={s} value={s}>{SESSION_NAME[s]}</option>)}
                  </select>
                </div>
                <div className="tabs small">
                  <button className={text === 'expert' ? 'on' : ''} onClick={() => setText('expert')}>Expert (P1/P4)</button>
                  <button className={text === 'reading' ? 'on' : ''} onClick={() => setText('reading')}>Session reading (P5)</button>
                  <button className={text === 'participant' ? 'on' : ''} onClick={() => setText('participant')}>Participant version (P3)</button>
                </div>
                {text === 'participant' && <div className="draft">{pv?.notice}. Written from the initial cartography.</div>}
                <div className="md">
                  {body ? <Markdown>{body}</Markdown> : <p className="mini">No session reading for the initial interview. Choose a later session.</p>}
                </div>
              </section>
            </div>

            <section className="card strip">
              <h3>Recent events impacting the cartography</h3>
              <div className="events">
                {recent.map((e, i) => (
                  <div className="event" key={e.id}>
                    <span style={{ color: EVENT_COLORS[i], background: EVENT_COLORS[i] + '1c' }}><Icon n="cal" s={16} /></span>
                    <div><b>{e.label}</b><small>{when(e)}</small></div>
                  </div>
                ))}
                <input ref={file} type="file" accept=".md,.txt" hidden onChange={(e) => {
                  const f = e.target.files?.[0]
                  e.target.value = ''
                  if (f) upload(f)
                }} />
                <button className="event add" disabled={p.all_sessions_loaded} onClick={() => file.current?.click()}>
                  <Icon n="plus" />{p.all_sessions_loaded ? 'All sessions added' : 'Add session'}
                </button>
                {p.all_sessions_loaded && <button className="reset" onClick={reset}>Reset for rehearsal</button>}
              </div>
            </section>
          </>
        )}
      </div>

      {rows && (
        <div className="veil">
          <div className="card pad run" role="dialog" aria-label="Adding the session">
            <h3>{runErr ? 'The session was not added' : 'Adding the session...'}</h3>
            <ul>
              {rows.map((r) => (
                <li key={r.step}>
                  <span className={r.done ? (r.ok ? 'dot ok' : 'dot bad') : 'dot'} />{r.step}
                  <small>
                    {!r.done && (r.chars ? `${r.chars} characters` : 'working...')}
                    {r.done && <Badge b={r.badge} />}
                    {r.done && r.badge !== 'cached' && r.badge !== 'sample' && ` ${((r.ms ?? 0) / 1000).toFixed(1)} s`}
                  </small>
                </li>
              ))}
            </ul>
            {runErr && (
              <>
                <p className="error">{runErr}</p>
                <button className="primary" onClick={() => { setRows(null); setRunErr('') }}>Close</button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
