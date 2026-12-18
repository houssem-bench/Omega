// What the server sends, and the words the page uses for it.
export type Statement = {
  id: string; subject: string; predicate: string; object: string; statedBy: string; status: string; source: string
  session: string; quote_fr: string; quote_en: string; date: string; verified: boolean | null; inUse: boolean
  note: string; rule: string | null; derivedFrom: string[]
}
export type GNode = {
  id: string; label: string; session: string; kind: 'Event' | 'Item'; classes: string[]; axes: string[]; status: string
  values: Record<string, string>; age: number | null; band: string | null; period: string | null
  resource: boolean; highBurden: boolean; inLoop: boolean; unverified: boolean; statements: string[]
}
export type GLink = {
  source_id: string; target_id: string; relation: string; status: string; inferred: boolean; rule: string | null
}
export type Loop = { nodes: string[]; strength: number }
export type Changed = { id: string; label: string; why: string }
export type Fact = { subject: string; predicate: string; object: string }
export type Diff = {
  items: { added: Changed[]; removed: Changed[]; strengthened: Changed[]; weakened: Changed[] }
  links: { added: Fact[]; withdrawn: Fact[] }
  loops: { formed: string[][]; broken: string[][]; weakened: string[][]; strengthened: string[][] }
}
export type IndexValue = { value: number; load: number; relief: number }
export type Schema = {
  axes: { id: string; name: string; colour: string; classes: string[] }[]; bands: string[]; periods: string[]
}
export type Rejected = { raw: any; reason: string }
export type Graph = {
  session: string; central_core: string; nodes: GNode[]; links: GLink[]; statements: Statement[]; events: string[]
  rejected: Rejected[]; diff: Diff | null; schema: Schema
  analysis: { loops: Loop[]; under_used: string[]; central: { item: string; neighbours: number } | null; index: IndexValue | null }
}
export type Person = {
  id: string; name: string; age: number; code: string
  practitioner: { name: string; role: string; initials: string }
  sessions: string[]; index: Record<string, IndexValue | null>; symptom_onset: string; last_session: string
  has_key: boolean; warning: string; model: string; events: GNode[]; all_sessions_loaded: boolean; dates: Record<string, string>
}
export type Carto = { session: string; cartography: string; reading: string | null; badges: Record<string, string> }
export type PersonVersion = { text: string; notice: string; badges: Record<string, string> }
export type Step = {
  name: string; ok: boolean; ms: number; badge: string; note?: string; model?: string
  prompt?: string; output?: string | null; result?: any
}
export type Trace = {
  session: string; steps: Step[]; rejected: Rejected[]; statements: Statement[]; schema: Schema
  weights: Record<string, number>; formula: string; index: Record<string, IndexValue | null>
}
export type StreamEvent = {
  type: string; step?: string; chars?: number; badge?: string; ms?: number; ok?: boolean; message?: string; session?: string
}

export const EVENT_COLOUR = '#9a95b3'
export const colourOf = (schema: Schema, n: { kind: string; axes: string[] }): string[] =>
  n.kind === 'Event' ? [EVENT_COLOUR] : n.axes.map((a) => schema.axes.find((x) => x.id === a)?.colour ?? EVENT_COLOUR)

export const SESSION_NAME: Record<string, string> = { initial: 'Initial', session_02: 'Session 2', session_03: 'Session 3' }
export const STATUS_NAME: Record<string, string> = {
  ReportedFact: 'Reported fact', ReasonableInference: 'Reasonable inference',
  ClinicalHypothesis: 'Clinical hypothesis', Uncertain: 'Uncertain',
}
export const SOURCE_NAME: Record<string, string> = {
  questionnaire: 'Questionnaire', notes_intake: 'Intake notes', session_02: 'Session 2 notes',
  session_03: 'Session 3 notes', shared_rules: 'Shared rules',
}
export const RELATION_NAME: Record<string, string> = {
  ledTo: 'led to', causes: 'causes', eases: 'eases', type: 'is a', ageAtEvent: 'at age', inAgeBand: 'is in age band',
  inPeriod: 'is in period', inMutualLoop: 'is in a loop with', crossAxisLink: 'crosses axes to',
  childhoodRootOf: 'is a childhood root of', relevantToLoop: 'is relevant to the loop of',
  causesIndirectly: 'indirectly causes', before: 'is before', after: 'is after',
}
export const BAND_NAME: Record<string, string> = {
  band_5_9: '5-9', band_10_14: '10-14', band_15_19: '15-19', band_20_24: '20-24', band_25_plus: '25+',
}
export const unsure = (s: string) => s === 'ClinicalHypothesis' || s === 'Uncertain'
export const when = (n: GNode) =>
  n.age === null ? 'age unknown' : `age ${n.age} • ${n.band ? BAND_NAME[n.band] : 'no band'} • ${n.period ?? 'no period'}`
export const day = (iso: string) =>
  iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : ''

export type DocSummary = { id: string; name: string; statements: number; reviewed: number; unverified: number }
export type DocStatement = Statement & {
  key: string; review: string | null; replaces?: string; stale?: string; subject_label: string; object_label: string
  options: { id: string; label: string }[]
}
export type DocDetail = {
  id: string; name: string; segments: { text: string; ids: string[] }[]; statements: DocStatement[]; unlocated: string[]; warning: string
  entities: { id: string; label: string; kind: string }[]
  predicates: { id: string; subject: string; target: string | null; values: string[] }[]
}

export type Knowledge = {
  axes: {
    id: string; name: string; colour: string
    classes: { name: string; definition: string; items: string[]; alignment: { term: string; kind: string } | null }[]
  }[]
  defined: { name: string; definition: string; items: string[] }[]
  relations: { name: string; from: string; to: string; meaning: string; inferred: boolean }[]
  values: Record<string, string[]>
  rules: { id: string; family: string; cap: string; sentence: string; swrl: string }[]
}

export type ReviewRow = {
  name: string; statements: number; accepted: number; bulk: number; rejected: number; corrected: number; pending: number
}
export type ReviewSummary = { sample: boolean; added: number; total: ReviewRow; by_document: ReviewRow[]; by_certainty: ReviewRow[] }

export type Effect = {
  index: (number | null)[]; removed: { subject: string; predicate: string; object: string }[]
  loops_broken: string[][]; loops_formed: string[][]
}

export type Quote = {
  id: string; subject: string; predicate: string; object: string; quote_fr: string; quote_en: string
  status: string; statedBy: string; source: string; verified: boolean | null; inUse: boolean; review: string | null
}
export type Link = {
  subject: string; subject_label: string; predicate: string; object: string; object_label: string
  status: string; rule: string | null; sentence: string | null; quotes: Quote[]
}
export type TItem = { id: string; label: string; axes: string[]; colour: string | null }
export type WorkNote = { loop: string[]; text: string; status: string; date: string }
export type TLoop = {
  id: string; items: TItem[]; why: Link[]; resources: (TItem & { links: Link[] })[]; roots: Link[]; note: WorkNote | null
}
export type Anchor = TItem & { status: string | null; loops: string[]; resources: TItem[]; quotes: Quote[] }
export type Points = { badge: string | null; draft: boolean; sections: { heading: string; points: { text: string; anchors: Anchor[] }[] }[] }
export type Treatments = {
  session: string; loops: TLoop[]; points: Points | null; under_used: TItem[]; orphans: WorkNote[]; sample: boolean
}

export type RuleRow = {
  rule: string; kind: 'SWRL' | 'OWL'; family: string; sentence: string
  made: number; kept: number; lose_support: number; fully_quoted: number
}
export type Overview = {
  session: string; sample: boolean
  participant: {
    sessions: number; items: number; items_by_axis: Record<string, number>; loops: number; inferred: number
    statements_by_status: Record<string, number>
  }
  review: ReviewSummary & { kept_when_read: { certainty: string; rate: number | null }[] }
  explainability: { rules: RuleRow[]; total: Omit<RuleRow, 'rule' | 'kind' | 'family' | 'sentence'> }
  ontology: {
    mapped: number; classes: number; left_open: string[]; forbidden_pairs: number
    conflicts: { item: string; label: string; pair: string[] }[]
  }
  concepts: Record<'pending' | 'map' | 'child' | 'reject', number>
}

export type Candidate = { id: string; label: string; source: string; score: number; via?: string }
export type NewConcept = {
  id: string; term: string; quote: string; document: string; candidates: Candidate[]
  verdict: 'pending' | 'map' | 'child' | 'reject'; target: string | null; date: string
}
export type ConceptList = { concepts: NewConcept[]; counts: Overview['concepts'] }
