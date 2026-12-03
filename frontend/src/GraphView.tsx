import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ForceGraph2D from 'react-force-graph-2d'
import ForceGraph3D from 'react-force-graph-3d'
import * as THREE from 'three'
import SpriteText from 'three-spritetext'
import { COLORS, Graph, RELATION_NAME, unsure } from './api'

// The participant sits in the middle, as in the mockup. Drawing only: it is not in the ontology.
const HUB = '__participant'
const FONT = '"Plus Jakarta Sans Variable", sans-serif'
const linkKey = (a: string, r: string, b: string) => `${a}|${r}|${b}`

/** White person drawn on the middle ball. */
function person(ctx: CanvasRenderingContext2D, x: number, y: number, r: number) {
  ctx.fillStyle = '#ffffff'
  ctx.beginPath()
  ctx.arc(x, y - r * 0.24, r * 0.25, 0, 2 * Math.PI)
  ctx.fill()
  ctx.beginPath()
  ctx.arc(x, y + r * 0.5, r * 0.46, Math.PI, 0)
  ctx.fill()
}

function personSprite(r: number) {
  const c = document.createElement('canvas')
  c.width = c.height = 128
  person(c.getContext('2d')!, 64, 64, 64)
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }))
  s.scale.set(r * 1.7, r * 1.7, 1)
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
    const shown = graph.nodes.filter((n) => !hidden.has(n.category))
    const category = new Map(shown.map((n) => [n.id, n.category]))
    const keep = (id: string, extra: object) => {
      const o = kept.current.get(id) ?? {}
      Object.assign(o, extra, { id })
      kept.current.set(id, o)
      return o
    }
    const hub = keep(HUB, { label: '', category: 'Hub', status: 'ReportedFact', strength: 3, fx: 0, fy: 0, fz: 0 })
    const nodes = [hub, ...shown.map((n) => keep(n.id, n))]
    const links = [
      ...shown.filter((n) => n.category !== 'LifeEvent').map((n) => (
        { source: HUB, target: n.id, relation: 'hub', strength: 1, status: 'ReportedFact', color: COLORS[n.category] })),
      ...graph.links.filter((l) => category.has(l.source_id) && category.has(l.target_id)).map((l) => (
        { ...l, source: l.source_id, target: l.target_id, color: COLORS[category.get(l.source_id)!] })),
    ]
    return { nodes, links }
  }, [graph, hidden])

  const marks = useMemo(() => {
    const nodes = new Map<string, string>()
    const links = new Map<string, string>()
    if (showDiff && graph.diff) {
      for (const k of ['added', 'strengthened', 'weakened'] as const) {
        graph.diff.nodes[k].forEach((n) => nodes.set(n.id, k))
        graph.diff.links[k].forEach((l) => links.set(linkKey(l.source_id, l.relation, l.target_id), k))
      }
    }
    return { nodes, links }
  }, [graph, showDiff])

  const onPath = useMemo(() => new Set(path.map((p, i) => `${p}>${path[(i + 1) % path.length]}`)), [path])
  const focus = path.length > 0
  const isPath = (l: any) =>
    (l.relation === 'maintains' || l.relation === 'triggers') && onPath.has(`${l.source_id}>${l.target_id}`)
  const linkColor = (l: any) => {
    if (l.relation === 'hub') return focus ? '#ece9f6' : l.color + '30'
    if (isPath(l)) return '#e0359b'
    if (focus) return '#d9d5ea'
    const k = marks.links.get(linkKey(l.source_id, l.relation, l.target_id))
    if (k === 'weakened') return '#f0802a'
    if (k) return '#1fa34a'
    return unsure(l.status) ? l.color + '77' : l.color
  }
  const linkWidth = (l: any) => (l.relation === 'hub' ? 0.3 : isPath(l) ? 2.6 : l.strength * 0.65)
  const radius = (n: any) => (n.id === HUB ? 13 : 4.2 + n.strength * 1.1)
  const dim = (n: any) => focus && n.id !== HUB && !path.includes(n.id)

  const object3D = useCallback((n: any) => {
    const g = new THREE.Group()
    const r = radius(n)
    const color = n.id === HUB ? '#2b0a78' : COLORS[n.category]
    const hollow = unsure(n.status)
    g.add(new THREE.Mesh(
      new THREE.SphereGeometry(r, 28, 28),
      new THREE.MeshPhongMaterial({ color, shininess: 90, transparent: true, opacity: dim(n) ? 0.18 : hollow ? 0.28 : 0.96 })))
    if (hollow) {
      g.add(new THREE.Mesh(
        new THREE.SphereGeometry(r * 1.03, 12, 10),
        new THREE.MeshBasicMaterial({ color, wireframe: true, transparent: true, opacity: dim(n) ? 0.1 : 0.55 })))
    }
    const k = marks.nodes.get(n.id)
    if (k) {
      const halo = new THREE.Mesh(
        new THREE.SphereGeometry(r * 1.5, 24, 24),
        new THREE.MeshBasicMaterial({ color: k === 'weakened' ? '#f0802a' : '#1fa34a', transparent: true, opacity: 0.22, depthWrite: false }))
      halos.current.push(halo)
      g.add(halo)
    }
    if (n.id === HUB) g.add(personSprite(r))
    else {
      const t = new SpriteText(n.label, 7)
      t.color = dim(n) ? '#c5c0d8' : '#1f1147'
      t.fontFace = FONT
      t.fontWeight = '600'
      ;(t as any).material.depthWrite = false
      t.position.set(0, r + 6, 0)
      g.add(t)
    }
    return g
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [marks, path])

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
    f.d3Force('charge')?.strength(use3D ? -170 : -260)
    f.d3Force('link')
      ?.distance((l: any) => (l.relation === 'hub' ? 78 : 58))
      .strength((l: any) => (l.relation === 'hub' ? 0.25 : 0.12))
    // The card is wider than it is tall, so the cloud is flattened to fill it.
    f.d3Force('flat', use3D ? (alpha: number) => data.nodes.forEach((n: any) => {
      n.vz -= (n.z ?? 0) * 0.35 * alpha
      n.vy -= (n.y ?? 0) * 0.2 * alpha
    }) : null)
    f.d3ReheatSimulation()
    const fit = () => {
      const g = fg.current
      if (!g) return
      if (!use3D) return g.zoomToFit(700, 45)
      const reach = (k: 'x' | 'y') => Math.max(40, ...data.nodes.map((n: any) => Math.abs(n[k] ?? 0)))
      const half = Math.tan((g.camera().fov * Math.PI) / 360)
      const z = Math.max((reach('y') + 22) / half, (reach('x') + 34) / (half * (size.w / size.h)))
      g.cameraPosition({ x: 0, y: 0, z: z + 20 }, { x: 0, y: 0, z: 0 }, 700)
    }
    const timers = [setTimeout(fit, 1200), setTimeout(fit, 3600)]
    return () => timers.forEach(clearTimeout)
  }, [data, use3D, size.w, size.h])

  const paint2D = (n: any, ctx: CanvasRenderingContext2D, scale: number) => {
    const r = radius(n)
    const color = n.id === HUB ? '#2b0a78' : COLORS[n.category]
    ctx.globalAlpha = dim(n) ? 0.2 : 1
    const k = marks.nodes.get(n.id)
    if (k) {
      ctx.beginPath()
      ctx.arc(n.x, n.y, r * 1.55, 0, 2 * Math.PI)
      ctx.fillStyle = k === 'weakened' ? '#f0802a44' : '#1fa34a44'
      ctx.fill()
    }
    ctx.beginPath()
    ctx.arc(n.x, n.y, r, 0, 2 * Math.PI)
    if (unsure(n.status)) {
      ctx.fillStyle = '#ffffff'
      ctx.fill()
      ctx.setLineDash([2, 1.6])
      ctx.lineWidth = 1.5
      ctx.strokeStyle = color
      ctx.stroke()
      ctx.setLineDash([])
    } else {
      ctx.fillStyle = color
      ctx.fill()
    }
    if (n.id === HUB) person(ctx, n.x, n.y, r)
    else {
      ctx.font = `600 ${Math.max(4.2, 11 / scale)}px ${FONT}`
      ctx.textAlign = 'center'
      ctx.fillStyle = '#1f1147'
      ctx.fillText(n.label, n.x, n.y - r - 3)
    }
    ctx.globalAlpha = 1
  }

  const common: any = {
    ref: fg, graphData: data, width: size.w, height: size.h, backgroundColor: 'rgba(255,255,255,0)',
    nodeLabel: () => '', linkColor, linkWidth,
    linkLabel: (l: any) => (l.relation === 'hub' ? '' : `${RELATION_NAME[l.relation]} (strength ${l.strength})`),
    linkDirectionalArrowLength: (l: any) => (l.relation === 'hub' || l.relation === 'linkedTo' ? 0 : 3.6),
    linkDirectionalArrowRelPos: 0.9,
    linkCurvature: (l: any) => (l.relation === 'hub' ? 0 : 0.12),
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
            <ForceGraph3D key="3d" {...common} nodeThreeObject={object3D} linkOpacity={0.75} showNavInfo={false} />
          </Try3D>
        ) : (
          <ForceGraph2D key="2d" {...common} nodeCanvasObject={paint2D} nodeVal={(n: any) => (radius(n) / 4) ** 2}
            linkLineDash={(l: any) => (l.source_id && unsure(l.status) ? [3, 2] : null)} />
        )}
    </div>
  )
}
