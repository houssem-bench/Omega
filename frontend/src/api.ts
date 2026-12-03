export type Evidence = { fr: string; en: string; source: string; session: string; verified: boolean }
export type GNode = {
  id: string; category: string; label: string; status: string; levels: string[]; strength: number
  date: string; first_session: string; source: string; verified: boolean; evidence: Evidence[]
}
export type GLink = { source_id: string; target_id: string; relation: string; strength: number; status: string; source: string }
export type Loop = { nodes: string[]; strength: number }
type Split<T> = { added: T[]; removed: T[]; strengthened: T[]; weakened: T[] }
export type Diff = {
  nodes: Split<{ id: string; label: string; strength: number }>
  links: Split<{ source_id: string; relation: string; target_id: string; strength: number }>
  loops: { formed: string[][]; broken: string[][]; weakened: string[][]; strengthened: string[][] }
}
export type IndexValue = { value: number; load: number; support: number }
export type Graph = {
  session: string; nodes: GNode[]; links: GLink[]; warnings: string[]; central_core: string; diff: Diff | null
  analysis: {
    loops: Loop[]; under_used: string[]; somatic: string[]
    central: { node: string; neighbours: number } | null; index: IndexValue | null
  }
}
export type Participant = {
  id: string; name: string; age: number; code: string
  practitioner: { name: string; role: string; initials: string }
  sessions: string[]; index: Record<string, IndexValue | null>; central_core: string; symptom_onset: string
  last_session: string; has_key: boolean; model: string; events: GNode[]; all_sessions_loaded: boolean
  dates: Record<string, string>
}
export type Carto = { session: string; cartography: string; reading: string | null; badges: Record<string, string> }
export type ParticipantVersion = { text: string; notice: string; badges: Record<string, string> }
export type Step = {
  name: string; ok: boolean; ms: number; badge: string; note?: string; model?: string
  prompt?: string; output?: string | null; result?: any
}
export type Trace = {
  session: string; steps: Step[]; warnings: string[]; weights: Record<string, number>
  formula: string; index: Record<string, IndexValue | null>
}
export type StreamEvent = {
  type: string; step?: string; chars?: number; badge?: string; ms?: number; ok?: boolean; message?: string; session?: string
}

const BASE = '/api/participants'
export const PID = 'participant_01'
const DOWN = 'The server is not answering. Is it running?'

async function problem(r: Response): Promise<Error> {
  try {
    const d = (await r.json()).detail
    if (typeof d === 'string') return new Error(d)
  } catch { /* the body was not JSON */ }
  return new Error(r.status >= 500 ? DOWN : `Error ${r.status}`)
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let r: Response
  try { r = await fetch(BASE + path, init) } catch { throw new Error(DOWN) }
  if (!r.ok) throw await problem(r)
  return r
}

async function get<T>(path: string): Promise<T> {
  return (await send(path)).json()
}

export const api = {
  participant: () => get<Participant>(`/${PID}`),
  graph: (s: string) => get<Graph>(`/${PID}/graph?session=${s}`),
  carto: (s: string) => get<Carto>(`/${PID}/cartography?session=${s}`),
  participantVersion: () => get<ParticipantVersion>(`/${PID}/participant-version`),
  trace: (s: string) => get<Trace>(`/${PID}/trace?session=${s}`),
  reset: () => send(`/${PID}/reset`, { method: 'POST' }),
  /** Sends a session note and reports each step as the server streams it. */
  async addSession(file: File, on: (e: StreamEvent) => void): Promise<string> {
    const form = new FormData()
    form.append('file', file)
    const r = await send(`/${PID}/sessions`, { method: 'POST', body: form })
    const reader = r.body!.getReader()
    const dec = new TextDecoder()
    let buf = ''
    let finished = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (value) buf += dec.decode(value, { stream: true })
      const lines = buf.split('\n')
      buf = lines.pop() ?? ''
      for (const l of lines) {
        if (!l.trim()) continue
        const e = JSON.parse(l) as StreamEvent
        if (e.type === 'error') throw new Error(e.message)
        if (e.type === 'finished') finished = e.session ?? ''
        on(e)
      }
      if (done) break
    }
    if (!finished) throw new Error('The connection stopped before the session was finished.')
    return finished
  },
}

export const COLORS: Record<string, string> = {
  Symptom: '#4a1fa8', Emotion: '#e0359b', Cognition: '#3b6fe0', Behaviour: '#f0802a',
  Context: '#6b6794', Resource: '#3f9d45', LifeEvent: '#b3aecb',
}
export const LEGEND: [string, string][] = [
  ['Symptom', 'Symptoms'], ['Emotion', 'Emotions'], ['Cognition', 'Cognitions'], ['Behaviour', 'Behaviours'],
  ['Context', 'Context'], ['Resource', 'Resources'], ['LifeEvent', 'Life events'],
]
export const SESSION_NAME: Record<string, string> = { initial: 'Initial', session_02: 'Session 2', session_03: 'Session 3' }
export const STATUS_NAME: Record<string, string> = {
  ReportedFact: 'Reported fact', ReasonableInference: 'Reasonable inference',
  ClinicalHypothesis: 'Clinical hypothesis', Uncertain: 'Uncertain',
}
export const SOURCE_NAME: Record<string, string> = {
  questionnaire: 'Questionnaire', notes_intake: 'Intake notes',
  session_02: 'Session 2 notes', session_03: 'Session 3 notes',
}
export const RELATION_NAME: Record<string, string> = {
  maintains: 'maintains', triggers: 'triggers', protectsAgainst: 'protects against',
  supports: 'supports', linkedTo: 'is linked to',
}
export const unsure = (s: string) => s === 'ClinicalHypothesis' || s === 'Uncertain'
export const day = (iso: string) =>
  iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : ''
