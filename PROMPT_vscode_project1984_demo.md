Build a working first demo of my school project, "Project 1984" (PFE, ISEP), in this empty folder. I'll present it live in about 5 minutes, alone and in English, to my tutors and jury, who are technical. The host company is Omega Human. Its product helps a practitioner turn a patient's questionnaire and session notes into a dynamic clinical "cartography" (a map of the case) shown as a graph. My project is the ontology layer underneath, built with Owlready2.

## Files I've put in this folder (read them all first)
- design/screenshots/omega_mockup.jpg: the host's AI-made mockup of the patient dashboard. This is the visual reference.
- inputs/PROMPTS_CARTO.docx: the host's five LLM prompts, in French: P1 initial cartography, P2 points to work on, P3 patient version, P4 cartography update after follow-up sessions, P5 single-session reading.
- inputs/NITRA_questionnaire_blank.pdf: the host's blank intake questionnaire, in French (Google Forms export, 15 pages): general info, global health, emotional state, childhood construction, "you as an adult".

## Before writing code
1. Describe the mockup back to me in a few lines: layout (left nav, patient header with tabs, left column with patient overview + timeline, centre 3D graph with category legend + 2D/3D toggle + automatic insights cards, right column, bottom "recent events" strip), colours (deep violet/indigo, category colours), typography and components. Match it closely.
2. Extract the five prompts from the .docx VERBATIM into prompts/p1_initial.md … prompts/p5_session.md. Keep the [placeholders]. Don't edit or translate them.
3. Check my machine: OS, Python 3.11+, Node 20+, `java -version`. Tell me what's missing and how to install it, then continue.

## Decisions already made (don't revisit)
- Language: the app and all generated outputs are in ENGLISH. The input documents are in FRENCH. The host's prompts are sent in French, VERBATIM, followed by a single added line: "Rédige l'intégralité de ta réponse en anglais." Evidence quotes keep the original French plus an English translation.
- Features in this demo: P1 initial cartography → graph; P4 update + P5 session reading after a follow-up session (this is what makes the cartography "dynamic"); P3 patient version. Out of scope: P2 and the AI assistant chat from the mockup. In the mockup's chat column, put a "Cartography" panel instead (see UI).
- LLM → graph in TWO PASSES: pass 1 runs the host prompt unchanged and gives the text cartography; pass 2 is OUR structured-extraction prompt (in English), which turns the pass-1 text + source documents into JSON nodes/links that go into the ontology.
- Fallback: if the Claude API fails, serve cached results (keyed by a hash of prompt + inputs + model) with a visible "cached" badge. No local NLP fallback.
- Score: the mockup's "global score /100" becomes an experimental index computed from the graph (see Ontology). Label it "Experimental, not a clinical measure" everywhere. No diagnosis is ever generated. The mockup's "principal diagnosis" field becomes "Central-core hypothesis" (P1 section II, one or two sentences).
- Stack: backend/ = FastAPI + Owlready2 (pinned in requirements.txt) + Anthropic Python SDK; frontend/ = React + Vite + TypeScript, with a dev proxy to the backend. One command starts both (a `make dev` or cross-platform script for my OS). Ports: 8000 and 5173. .env.example with ANTHROPIC_API_KEY and LLM_MODEL; never commit .env.
- Data: FICTIONAL ONLY. Show a "Fictional demo data" banner. Don't reuse the mockup's patient or doctor names; invent new ones.

## Sample data (you write it, in French, all fictional)
One fictional adult patient. Make the case coherent and clinically plausible, but not sensational:
- data/patient_01/questionnaire.pdf: the N.I.T.R.A. questionnaire FILLED IN. Reproduce the blank form's sections and question headings, with realistic, detailed answers in French. Generate the PDF from a source file kept in data/patient_01/src/.
- data/patient_01/notes_intake.md: the practitioner's intake notes. Follow what P1 asks for: key biographical facts, exact phrases the patient said, repetitions, contradictions, body reactions, relational elements, turning points, the practitioner's clinical intuitions.
- data/patient_01/session_02.md: follow-up session notes. Pre-computed, so the timeline already shows one evolution.
- data/patient_01/session_03.md: follow-up session notes I'll add LIVE in the demo. They must visibly change the graph: one maintenance loop weakens, one resource gets stronger, one new element appears.

## PDF ingestion
- Extract text with pdfplumber (or pypdf as a fallback), and map answers to questions using the blank template's question headings. Store the result as structured JSON: section → question → answer.
- Make the parser tolerant of Google Forms page headers and footers (date, URL, "Page x sur 15").

## Ontology (backend/onto/) with Owlready2
Model the graph that P1/P4 imply, not my old example:
- Node classes, matching the mockup legend: Symptom, Emotion, Cognition, Behaviour, Context, Resource. Also LifeEvent, for the timeline and the "recent events" strip.
- PsycheLevel individuals, taken from P1's 5-level model: Archaic, Affective, Symbolic, Cognitive, Identity. Each node has `atLevel` (one or more).
- EpistemicStatus, kept in every node and link, following P1's rule 3: ReportedFact, ReasonableInference, ClinicalHypothesis, Uncertain.
- Link properties: maintains, triggers, protectsAgainst, supports (resource → node), linkedTo. Each link carries a strength (1–3), a status, and a provenance (source document + session).
- Every node has an English label, a French evidence quote + English translation, a source document and the session where it first appeared. Validate in Python that each French quote really appears in the source text. Flag a node that fails this check as unverified; never drop it silently.
- Sessions: snapshot the graph after each session (initial, s02, s03), so the UI can compare them.
- Reasoning, where it earns its place:
  - HermiT: consistency + classification. Example: a defined class SomaticSymptom ≡ Symptom ⊓ atLevel value Archaic, or similar, whatever fits the data.
  - SWRL + Pellet: e.g. maintains(?a,?b), maintains(?b,?a) -> inMutualLoop(?a,?b). Pitfall: HermiT crashes on SWRL rules that use built-ins. Run HermiT before adding any rule with built-ins, or keep built-in rules for Pellet only. Never silently drop a rule.
  - SPARQL (Owlready2), property paths: find maintenance loops = cycles over `maintains`/`triggers` of length 2–5 → the "Critical loop detected" insight.
  - close_world on Resource nodes, to infer "under-used resource" (a resource that supports at most one node) → the "Under-used resource" insight.
  - Python (networkx is fine): degree/betweenness centrality → the "Central node" insight.
- Experimental index (0–100): a transparent formula built from active maintenance loops (link strength × epistemic-status weight, e.g. fact 1.0, inference 0.7, hypothesis 0.4, uncertain 0.2), lowered by resource support. Document it in the README and in the "How it works" tab. It must change between sessions in line with the P4 update.

## LLM pipeline (backend/llm/)
- P1: questionnaire JSON + intake notes go into P1's material placeholder → text cartography (sections I–XIII, XIV only if the material has symbolic or psychosomatic leads).
- Pass 2 (ours): P1 text + sources → JSON (Pydantic schema), so everything lands in the ontology.
- P3: patient version, from the P1 cartography. Show it as "Draft: practitioner review required before sharing".
- Per follow-up session: P5 (session reading), then P4 (cartography update), with the previous cartography + the new notes. Then pass 2 again, producing a DIFF: nodes added / strengthened / weakened / removed, and loops broken or formed.
- Outputs are long: stream them, use generous max_tokens and timeouts, and show progress in the UI. Cache every call.
- `make precompute`: runs P1, P3 and the s02 update, and pre-warms the cache for s03, so the demo works offline.

## API (FastAPI)
GET /patients, GET /patients/{id}, GET /patients/{id}/graph?session=…, GET /patients/{id}/cartography?session=…, GET /patients/{id}/patient-version, POST /patients/{id}/sessions (upload a session note .md/.txt → P5 + P4 + pass 2, streaming progress), GET /patients/{id}/trace?session=…

## Front end: match the mockup, in English, with two top-level tabs
1. "Patient": the mockup layout.
   - Left column: patient overview (central-core hypothesis, symptom onset, last session, experimental index gauge labelled experimental) and a timeline of the sessions/life events.
   - Centre: the graph, 3D by default with a 2D toggle (react-force-graph-3d/-2d). Node colours follow the legend categories; hollow or dashed styling for hypothesis/uncertain; click a node → side drawer with its evidence quotes (FR + EN), status, level(s) and links. Below it, the three automatic insight cards: Central node, Critical loop, Under-used resource.
   - Right column: "Cartography" panel with tabs "Expert (P1/P4)", "Session reading (P5)" and "Patient version (P3)", rendered as markdown, with a session selector.
   - Bottom strip: "Recent events impacting the cartography" plus an "Add session" button (upload session_03.md live).
   - After an update, animate the graph change and show the diff (added/strengthened/weakened/removed).
2. "How it works" (for the jury): the pipeline as steps (PDF parse → P1 → pass 2 → Owlready2 assert → HermiT → Pellet/SWRL → SPARQL loops → close_world → index), each with status, timing and a cached/live badge; the exact prompt sent (collapsible); the pass-2 JSON; the SWRL rules and which bindings fired; the SPARQL loop query and its rows; the index formula and its value per session; a short note on what's planned next (ROBOT/SSSOM pipeline, aligning Emotion with MFOEM and childhood events with ACESO, SHACL validation).
- The mockup's other nav items are visible but disabled. Clear loading/error states. Nothing may crash on stage.

## Tests (pytest)
- The PDF parser recovers every question of the filled questionnaire.
- The pass-2 JSON validates; every node has a status and a verified quote (or is flagged unverified).
- The ontology is consistent (HermiT); the loop SPARQL finds the loop that the sample data was written to contain.
- After session_03, the targeted loop is weaker, the targeted resource is stronger and the index changes in the expected direction.
- With the API key unset, everything works from the cache.

## Deliverables
- README.md: setup on my OS, .env, `make precompute`, the one command to run, how to rehearse offline, the index formula, the data-privacy note. Real patient data would be health data under GDPR (art. 9) and would need consent, HDS-certified hosting in France, and a reviewed policy for sending it to an LLM API. That's out of scope; the demo uses fictional data only.
- TALK_TRACK.md: English, solo, about 5 minutes, mapped to clicks. Suggested flow: problem + inputs (questionnaire PDF + notes) → initial cartography and graph → insights (central node, loop, resource) → live "Add session" with session_03 → the graph changes, plus the diff → "How it works" tab → what's next. Add 5 likely jury questions with short answers: why an ontology and not just the LLM text; why Owlready2; hallucination control (verbatim prompts, evidence-quote verification, epistemic status, practitioner review); privacy/GDPR; what the index means and its limits.

## Done means
- `make precompute`, then the one command, starts everything, and the demo flow works end to end in the browser.
- `pytest` passes.
- It works both with the API key (live) and without it (cache).
- Show me screenshots of both tabs before and after adding session_03, side by side with the mockup, and list anything you couldn't match.

Work in small steps, and run things as you go. Don't stop for routine choices; decide and note them in the README. Ask me only if the host's materials contradict this brief.
