import type { Carto, ConceptList, DocDetail, DocSummary, Graph, Knowledge, ReviewSummary, Effect, Overview, Treatments, Person, PersonVersion, StreamEvent, Trace } from './types'

export type Review = {
  key: string; verdict: 'accept' | 'reject' | 'correct' | 'undo'; reason?: string
  change?: { object: string; status: string }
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
  person: () => get<Person>(`/${PID}`),
  graph: (s: string) => get<Graph>(`/${PID}/graph?session=${s}`),
  carto: (s: string) => get<Carto>(`/${PID}/cartography?session=${s}`),
  personVersion: () => get<PersonVersion>(`/${PID}/participant-version`),
  trace: (s: string) => get<Trace>(`/${PID}/trace?session=${s}`),
  knowledge: () => (fetch('/api/knowledge').then(async (r) => {
    if (!r.ok) throw await problem(r)
    return r.json()
  }, () => { throw new Error(DOWN) }) as Promise<Knowledge>),
  documents: () => get<DocSummary[]>(`/${PID}/documents`),
  document: (id: string) => get<DocDetail>(`/${PID}/documents/${id}`),
  review: (body: Review) => send(`/${PID}/reviews`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }),
  acceptAll: (keys: string[]) => send(`/${PID}/reviews/accept`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ keys }),
  }),
  preview: (body: Review) => send(`/${PID}/reviews/preview`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then((r) => r.json() as Promise<Effect>),
  addFact: (body: Record<string, string>) => send(`/${PID}/facts`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }),
  results: () => get<ReviewSummary>(`/${PID}/reviews/summary`),
  exportUrl: `${BASE}/${PID}/reviews/export`,
  treatments: () => get<Treatments>(`/${PID}/treatments`),
  dashboard: () => get<Overview>(`/${PID}/dashboard`),
  concepts: () => get<ConceptList>(`/${PID}/concepts`),
  proposeConcept: (body: { term: string; quote: string; document: string }) => send(`/${PID}/concepts`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then((r) => r.json() as Promise<ConceptList>),
  decideConcept: (id: string, verdict: string, target: string | null) => send(`/${PID}/concepts/${id}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ verdict, target }),
  }).then((r) => r.json() as Promise<ConceptList>),
  conceptsExportUrl: `${BASE}/${PID}/concepts/export`,
  note: (body: { loop: string[]; text: string; status: string }) => send(`/${PID}/treatments/notes`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then((r) => r.json() as Promise<Treatments>),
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
