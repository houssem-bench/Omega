import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import ForceGraph3D from 'react-force-graph-3d'
import * as THREE from 'three'
import SpriteText from 'three-spritetext'
import { colourOf, Graph, RELATION_NAME, STATUS_NAME, unsure } from './types'

// The participant sits in the middle, as in the mockup. Drawing only: these lines are not statements.
const HUB = '__participant'
const HUB_COLOUR = '#2b0a78'
const INFERRED = '#8a63e6'
const FONT = '"Plus Jakarta Sans Variable", sans-serif'
const LINK_COLOUR: Record<string, string> = { ledTo: '#8d88a8', causes: '#4a3f78', eases: '#3f9d45' }

function person(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  ctx.fillStyle = '#ffffff'
  ctx.beginPath()
  ctx.arc(x, y - r * 0.24, r * 0.25, 0, 2 * Math.PI)
  ctx.fill()
  ctx.beginPath()
  ctx.arc(x, y + r * 0.5, r * 0.46, Math.PI, 0)
  ctx.fill()
}

/** A small flat picture that always faces the viewer. */
function sprite(size: number, draw: (ctx: CanvasRenderingContext2D) => void) {
  const c = document.createElement('canvas')
  c.width = c.height = 128
  draw(c.getContext('2d')!)
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }))
  s.scale.set(size, size, 1)
  return s
}

function hasWebGL() {
  try { return !!document.createElement('canvas').getContext('webgl2') } catch { return false }
}

/** If 3D fails on stage (graphics driver), show 2D instead of a blank page. */
class Try3D extends React.Component<{ onFail: () => void; children: React.ReactNode }, { bad: boolean }> {
  state = { bad: false }
  static getDerivedStateFromError() { return { bad: true } }
  componentDidCatch() { this.props.onFail() }
  render() { return this.state.bad ? null : this.props.children }
}

type Props = {
  graph: Graph; mode: '2d' | '3d'; hidden: Set<string>; path: string[]; showDiff: boolean
  onSelect: (id: string) => void; onNo3D: () => void
}

export default function GraphView({ graph, mode, hidden, path, showDiff, onSelect, onNo3D }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const fg = useRef<any>(null)
  const kept = useRef(new Map<string, any>())
  const halos = useRef<THREE.Mesh[]>([])
  const [size, setSize] = useState({ w: 600, h: 400 })
  const use3D = mode === '3d'

  useEffect(() => { if (use3D && !hasWebGL()) onNo3D() }, [use3D, onNo3D])

  useEffect(() => {
    const ro = new ResizeObserver(([e]) =>
      setSize({ w: Math.max(200, e.contentRect.width), h: Math.max(200, e.contentRect.height) }))
    ro.observe(box.current!)
    return () => ro.disconnect()
  }, [])

  // Same node objects between sessions, so nodes keep their place and the change is easy to follow.
  const data = useMemo(() => {
    const visible = (n: { kind: string; axes: string[] }) =>
      n.kind === 'Event' ? !hidden.has('Event') : n.axes.some((a) => !hidden.has(a))
    const shown = graph.nodes.filter(visible)
    const ids = new Set(shown.map((n) => n.id))
    const keep = (id: string, extra: object) => {
      const o = kept.current.get(id) ?? {}
      Object.assign(o, extra, { id })
      kept.current.set(id, o)
      return o
    }
    const hub = keep(HUB, { label: '', status: 'ReportedFact', colours: [HUB_COLOUR], fx: 0, fy: 0, fz: 0 })
    const nodes = [hub, ...shown.map((n) => keep(n.id, { ...n, colours: colourOf(graph.schema, n) }))]
    const links = [
      // Events are tied to the middle too, with an invisible line, so unlinked ones do not drift away.
      ...shown.map((n) => ({ source: HUB, target: n.id, relation: 'hub', status: 'ReportedFact', inferred: false, unseen: n.kind === 'Event' })),
      ...graph.links
        .filter((l) => ids.has(l.source_id) && ids.has(l.target_id) && !(l.inferred && hidden.has('Inferred')))
        .map((l) => ({ ...l, source: l.source_id, target: l.target_id })),
    ]
    return { nodes, links }
  }, [graph, hidden])

  const marks = useMemo(() => {
    const nodes = new Map<string, string>()
    const links = new Set<string>()
    if (showDiff && graph.diff) {
      for (const k of ['added', 'strengthened', 'weakened'] as const) graph.diff.items[k].forEach((n) => nodes.set(n.id, k))
      graph.diff.links.added.forEach((l) => links.add(`${l.subject}|${l.predicate}|${l.object}`))
    }
    return { nodes, links }
  }, [graph, showDiff])

  const onPath = useMemo(() => new Set(path.map((p, i) => `${p}>${path[(i + 1) % path.length]}`)), [path])
  const focus = path.length > 0
  const isPath = (l: any) => l.relation === 'causes' && onPath.has(`${l.source_id}>${l.target_id}`)
  const faint = (l: any) => unsure(l.status)
  const linkColour = (l: any) => {
    if (l.relation === 'hub') return l.unseen ? 'rgba(255,255,255,0)' : '#ece9f6'
    if (isPath(l)) return '#e0359b'
    if (focus) return '#e3dff0'
    if (marks.links.has(`${l.source_id}|${l.relation}|${l.target_id}`)) return '#1fa34a'
    const c = l.inferred ? INFERRED : LINK_COLOUR[l.relation]
    return faint(l) ? c + '66' : c
  }
  const linkWidth = (l: any) => (l.relation === 'hub' ? 0.2 : isPath(l) ? 2.4 : 1)
  const radius = (n: any) => (n.id === HUB ? 12 : n.highBurden ? 7 : 5.6)
  const dim = (n: any) => focus && n.id !== HUB && !path.includes(n.id)
  const opacity = (n: any) => (dim(n) ? 0.15 : unsure(n.status) ? 0.4 : 0.96)
  const caption = (n: any) => `${n.label}\n${n.classes.join(' + ')}`

  const object3D = useCallback((n: any) => {
    const g = new THREE.Group()
    const r = radius(n)
    const share = (2 * Math.PI) / n.colours.length // a split ball for an item on two axes
    n.colours.forEach((c: string, i: number) => g.add(new THREE.Mesh(
      new THREE.SphereGeometry(r, 28, 28, i * share, share),
      new THREE.MeshPhongMaterial({ color: c, shininess: 90, transparent: true, opacity: opacity(n), side: THREE.DoubleSide }))))
    if (n.id === HUB) {
      g.add(sprite(r * 1.7, (ctx) => person(ctx, 64, 64, 64)))
      return g
    }
    if (n.resource) {
      g.add(sprite(r * 3.1, (ctx) => {
        ctx.strokeStyle = dim(n) ? '#3f9d4533' : '#2c7a33'
        ctx.lineWidth = 7
        ctx.beginPath()
        ctx.arc(64, 64, 54, 0, 2 * Math.PI)
        ctx.stroke()
      }))
    }
    const k = marks.nodes.get(n.id)
    if (k) {
      const halo = new THREE.Mesh(
        new THREE.SphereGeometry(r * 1.6, 24, 24),
        new THREE.MeshBasicMaterial({ color: k === 'weakened' ? '#f0802a' : '#1fa34a', transparent: true, opacity: 0.22, depthWrite: false }))
      halos.current.push(halo)
      g.add(halo)
    }
    const t = new SpriteText(caption(n), 5.6)
    t.color = dim(n) ? '#c5c0d8' : '#1f1147'
    t.fontFace = FONT
    t.fontWeight = '600'
    ;(t as any).material.depthWrite = false
    t.position.set(0, r + 8, 0)
    g.add(t)
    return g
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [marks, path])

  // Asserted links get a word on the line. Inferred links are drawn dashed.
  const linkObject = useCallback((l: any) => {
    if (l.relation === 'hub') return null
    if (!l.inferred) {
      const t = new SpriteText(RELATION_NAME[l.relation], 3.4)
      t.color = focus && !isPath(l) ? '#e3dff0' : '#77719a'
      t.fontFace = FONT
      ;(t as any).material.depthWrite = false
      return t
    }
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
      new THREE.LineDashedMaterial({ color: focus ? '#e3dff0' : INFERRED, dashSize: 3, gapSize: 2.4, transparent: true, opacity: faint(l) ? 0.45 : 0.9 }))
    line.frustumCulled = false
    return line
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, marks])

  const placeLink = useCallback((o: any, { start, end }: any, l: any) => {
    if (!o || l.relation === 'hub') return false
    if (!l.inferred) {
      o.position.set((start.x + end.x) / 2, (start.y + end.y) / 2 + 1.5, (start.z + end.z) / 2)
      return true
    }
    if (!o.geometry) return false
    o.geometry.setFromPoints([new THREE.Vector3(start.x, start.y, start.z), new THREE.Vector3(end.x, end.y, end.z)])
    o.computeLineDistances()
    return true
  }, [])

  // Changed nodes pulse gently.
  useEffect(() => {
    let id = 0
    const beat = (t: number) => {
      const s = 1 + 0.14 * Math.sin(t / 260)
      halos.current.forEach((h) => h.scale.setScalar(s))
      id = requestAnimationFrame(beat)
    }
    id = requestAnimationFrame(beat)
    return () => { cancelAnimationFrame(id); halos.current = [] }
  }, [marks])

  useEffect(() => {
    const f = fg.current
    if (!f) return
    f.d3Force('charge')?.strength(use3D ? -190 : -330)
    f.d3Force('link')
      ?.distance((l: any) => (l.relation === 'hub' ? 78 : 58))
      .strength((l: any) => (l.relation === 'hub' ? 0.2 : l.inferred ? 0.02 : 0.12))
    // The card is wider than it is tall, so the cloud is flattened to fill it.
    f.d3Force('flat', use3D ? (alpha: number) => data.nodes.forEach((n: any) => {
      n.vz -= (n.z ?? 0) * 0.35 * alpha
      n.vy -= (n.y ?? 0) * 0.12 * alpha
    }) : null)
    f.d3ReheatSimulation()
    const fit = () => {
      const g = fg.current
      if (!g) return
      if (!use3D) return g.zoomToFit(700, 45)
      const reach = (k: 'x' | 'y') => Math.max(40, ...data.nodes.map((n: any) => Math.abs(n[k] ?? 0)))
      const half = Math.tan((g.camera().fov * Math.PI) / 360)
      const z = Math.max((reach('y') + 24) / half, (reach('x') + 34) / (half * (size.w / size.h)))
      g.cameraPosition({ x: 0, y: 0, z: z + 10 }, { x: 0, y: 0, z: 0 }, 700)
    }
    const timers = [setTimeout(fit, 1200), setTimeout(fit, 3600)]
    return () => timers.forEach(clearTimeout)
  }, [data, use3D, size.w, size.h])

  const paint2D = (n: any, ctx: CanvasRenderingContext2D, scale: number) => {
    const r = radius(n)
    const k = marks.nodes.get(n.id)
    if (k) {
      ctx.beginPath()
      ctx.arc(n.x, n.y, r * 1.6, 0, 2 * Math.PI)
      ctx.fillStyle = k === 'weakened' ? '#f0802a44' : '#1fa34a44'
      ctx.fill()
    }
    ctx.globalAlpha = opacity(n)
    n.colours.forEach((c: string, i: number) => {
      const from = -Math.PI / 2 + (i * 2 * Math.PI) / n.colours.length
      ctx.beginPath()
      ctx.moveTo(n.x, n.y)
      ctx.arc(n.x, n.y, r, from, from + (2 * Math.PI) / n.colours.length)
      ctx.fillStyle = c
      ctx.fill()
    })
    ctx.globalAlpha = dim(n) ? 0.25 : 1
    if (n.id === HUB) person(ctx, n.x, n.y, r)
    else {
      if (n.resource) {
        ctx.beginPath()
        ctx.arc(n.x, n.y, r * 1.35, 0, 2 * Math.PI)
        ctx.strokeStyle = '#2c7a33'
        ctx.lineWidth = 1.2
        ctx.stroke()
      }
      const px = Math.max(3.6, 10.5 / scale)
      ctx.textAlign = 'center'
      ctx.fillStyle = '#1f1147'
      ctx.font = `600 ${px}px ${FONT}`
      ctx.fillText(n.label, n.x, n.y - r - 3 - px)
      ctx.fillStyle = '#77719a'
      ctx.font = `${px * 0.82}px ${FONT}`
      ctx.fillText(n.classes.join(' + '), n.x, n.y - r - 3)
    }
    ctx.globalAlpha = 1
  }

  const paintLink2D = (l: any, ctx: CanvasRenderingContext2D, scale: number) => {
    if (l.relation === 'hub' || l.inferred || scale < 0.9) return
    ctx.font = `${Math.max(2.4, 8 / scale)}px ${FONT}`
    ctx.textAlign = 'center'
    ctx.fillStyle = focus && !isPath(l) ? '#d9d5ea' : '#77719a'
    ctx.fillText(RELATION_NAME[l.relation], (l.source.x + l.target.x) / 2, (l.source.y + l.target.y) / 2 - 1)
  }

  const common: any = {
    ref: fg, graphData: data, width: size.w, height: size.h, backgroundColor: 'rgba(255,255,255,0)',
    nodeLabel: () => '', linkColor: linkColour, linkWidth,
    linkLabel: (l: any) => (l.relation === 'hub' ? '' : `${RELATION_NAME[l.relation]} (${STATUS_NAME[l.status]}${l.rule ? `, rule ${l.rule}` : ''})`),
    linkDirectionalArrowLength: (l: any) => (l.relation === 'hub' || l.relation === 'inMutualLoop' ? 0 : 3.4),
    linkDirectionalArrowRelPos: 0.88,
    linkCurvature: (l: any) => (l.relation === 'hub' || l.inferred ? 0 : 0.12),
    linkDirectionalParticles: (l: any) => (isPath(l) ? 4 : 0),
    linkDirectionalParticleWidth: 2.4, linkDirectionalParticleSpeed: 0.008,
    onNodeClick: (n: any) => { if (n.id !== HUB) onSelect(n.id) },
    cooldownTime: 4000,
  }
  return (
    <div className="graphbox" ref={box}>
      {use3D
        ? (
          <Try3D onFail={onNo3D}>
            <ForceGraph3D key="3d" {...common} nodeThreeObject={object3D} linkOpacity={0.75} showNavInfo={false}
              linkThreeObject={linkObject as any} linkThreeObjectExtend={(l: any) => !l.inferred} linkPositionUpdate={placeLink as any} />
          </Try3D>
        ) : (
          <ForceGraph2D key="2d" {...common} nodeCanvasObject={paint2D} nodeVal={(n: any) => (radius(n) / 4) ** 2}
            linkLineDash={(l: any) => (l.inferred ? [4, 3] : null)}
            linkCanvasObjectMode={() => 'after'} linkCanvasObject={paintLink2D} />
        )}
    </div>
  )
}
