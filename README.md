# Project 1984: first demo

PFE 2026–2027 · ISEP · host company: Omega Human

Project 1984 is the ontology layer behind Omega Human's dynamic clinical cartography. A practitioner's material about a participant goes through the host's LLM prompts: the N.I.T.R.A. intake questionnaire, then session notes. The result is turned into **statements** in a **personal graph** built on a **shared schema**, with three axes (social, mental, physical). Owlready2 reasons over the graph with shared rules, and the result drives an interactive graph for the practitioner.

> **Fictional data only.** Every participant, questionnaire and session note in this repo is invented. No diagnosis is ever produced. The index is experimental and is not a clinical measure. See [Privacy](#privacy).

## What the demo shows (about 5 min)

1. **Input:** a filled N.I.T.R.A. questionnaire (PDF, French) and the practitioner's intake notes.
2. **Initial cartography:** the host's prompt P1 writes the expert cartography. Our second pass turns it into statements.
3. **One input, three axes:** "parents' separation" led to a family change (social) and a fear of abandonment (mental). That fear causes anxiety (mental), which causes poor sleep (physical).
4. **Graph + insights:** nodes coloured by axis, with three insights (central item, critical loop, under-used resource) and an experimental index.
5. **Live update:** a new session note is added. P5 reads the session, P4 updates the cartography, the graph is rebuilt, and the app shows a diff.
6. **Participant version:** P3 gives a plain-language draft, which the practitioner must review before sharing.
7. **"How it works" tab:** the prompts, the statements, SHACL, the reasoners, the rules that fired with their resulting status, the SPARQL loop query and the index.

The app and all outputs are in English. The inputs stay in French.

## Set up (Windows 11)

You need Python 3.11+, Node 20+, Java 8 or newer, and `make`. Run these in PowerShell, in this folder:

```
make setup
copy .env.example .env
.venv\Scripts\python rules\rules_smoke_test.py
make precompute
make dev
```

Skip the `copy` line if `.env` already exists. Then open http://localhost:5173. Press Ctrl+C to stop.

| Command | What it does |
|---|---|
| `make setup` | Installs the Python and web libraries |
| `make precompute` | Runs P1, P3 and the session 2 update, and saves the answers needed for session 3 |
| `make dev` | Starts the server (port 8000) and the page (port 5173) |
| `make test` | Runs the automatic tests (about 3 minutes) |
| `make samples` | Rewrites the hand-made sample answers |

### Java and Owlready2

**Keep `owlready2==0.49`.** Versions 0.50 and 0.51 include a Pellet that needs Java 25. Version 0.49 works with Java 8 and newer. It was checked with Java 21 (rules file) and with Java 11.0.12 (this computer). If Java is not found, set `JAVA_EXE` in `.env`.

### The `.env` file

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | Your Claude key. Leave empty to work offline. |
| `LLM_MODEL` | Claude model. Default: `claude-opus-5-5` |
| `LLM_MODE` | `cache_first`: use a saved answer if there is one. `live_first`: ask Claude, and use a saved answer only if that fails. |
| `LLM_MAX_TOKENS`, `LLM_TIMEOUT_SECONDS` | Limits for one call |
| `BACKEND_PORT`, `FRONTEND_PORT` | 8000 and 5173 |
| `JAVA_EXE` | Path to Java, only if it is not found by itself |

Never share or commit `.env`. It is listed in `.gitignore`.

### Where an answer comes from

| Badge | Meaning |
|---|---|
| **live** | Claude answered just now |
| **cached** | Claude answered earlier and the answer was saved |
| **sample** | Written by hand for testing. **Not from Claude.** |

Samples are used only when there is no real saved answer and no key is set or Claude cannot be reached. Saved answers are found by a hash of the model, the full prompt (which contains the inputs) and the JSON shape. Pass 2 also has a prompt version (`PASS2_VERSION` in `backend/llm/prompts.py`), so changing pass 2 never invalidates the host prompts' answers.

### Rehearse offline

1. Once, with a key: `make precompute`
2. Empty `ANTHROPIC_API_KEY`, then `make dev`
3. Press **Add session** and choose `data/participant_01/session_03.md`
4. Press **Reset for rehearsal** to start over

To replay the whole demo in a browser and take screenshots, start the app, then run `python scripts/rehearse.py` (needs Playwright and Chrome).

## Architecture

```
Project 1984 shared schema
  upper layer · 3 axis modules · statements · age bands · periods · before/after · value lists · SHACL · shared rules
        │
Participant ──► Personal graph (one per participant, same structure)
questionnaire     statements stated by: participant · practitioner · extraction · reasoner
notes / sessions
(scales, journal: later)
```

The pipeline:

```
PDF parse ─► P1 (host prompt, word for word) ─► pass 2 (our extraction) ─► statements ─► personal graph
   ─► SHACL ─► HermiT ─► Pellet + shared rules ─► reasoner statements ─► SPARQL loops ─► close_world
   ─► centrality ─► SHACL again ─► index ─► SQLite ─► page
```

## Shared schema

| Part | Content |
| --- | --- |
| Upper layer | Participant · Event · Item · Statement · AgeBand · Period · Session · SourceDocument |
| Social axis (orange) | SocialImpact · Relationship · SocialContext |
| Mental axis (blue) | Feeling · Thought · Belief · CopingStrategy |
| Physical axis (green) | BodyState · BodySymptom · MedicalCondition · HealthBehaviour |
| Relations | ledTo (event → item) · causes (item → item) · eases · before / after |
| Value lists | intensity · frequency · quality · duration · polarity · statedBy · epistemic status |
| Age bands | 5–9 · 10–14 · 15–19 · 20–24 · 25+ (no band under 5) |
| Periods | childhood < 15 · adolescence 15–19 · adulthood 20+ |

The axis class list is a first proposal, to review. Each axis is one short file in `backend/onto/shared/`: change a class there and the prompt, the checks and the page follow.

**Statements.** Every fact records who stated it (participant, practitioner, extraction or reasoner), its status, its source document, its session, and a French quote with an English translation. The fact is also written as a direct triple, because rules and reasoners read direct triples. A quote that is not found in the source is flagged *unverified*, never dropped. Every class, relation and value must come from the schema: anything else is rejected, logged and shown in "How it works".

## Shared rules

All 22 rules are in [`rules/shared_rules.yaml`](rules/shared_rules.yaml). None is written in the code. [`rules/rules_smoke_test.py`](rules/rules_smoke_test.py) checks them on a small example.

| Family | What it infers | Status of the result |
| --- | --- | --- |
| Age bands, periods | band and period from age | same as the input |
| Inheritance | everything an event *led to* takes the event's band and period | same as the input |
| Event order | before/after, from exact ages or from bands | same as the input |
| Loops | mutual loops, items in a loop, resources relevant to a loop, childhood roots | at most inference, or hypothesis for childhood roots |
| Cross-axis | direct `causes` links between two axes | at most hypothesis |

HermiT classifies two defined classes: *Resource* (polarity = resource) and *HighBurden* (severe, or moderate and often). Everything inferred becomes a statement stated by the reasoner, linked to the statements it came from. This includes what comes from the schema itself (transitive `before`, inverse `after`, `causesIndirectly`). Those have rule ids starting with `OWL-`.

## The experimental index

```
load   = for each item on a loop: intensity (1 to 3) x 1.5 if HighBurden x status weight
relief = for each resource that eases such an item: how often it is used (1 to 4) x status weight
index  = 100 x load / (load + relief + 4)
```

Status weights: reported fact 1.0, reasonable inference 0.7, clinical hypothesis 0.4, uncertain 0.2. An item's status weight is that of its inferred "in a loop" statement. A value that was not stated counts as 1. The constant 4 keeps a very small graph from scoring 100. The weights and the constant are design choices. They have not been validated on participants.

## Choices made while building

- **One start per item.** `inAgeBand` and `inPeriod` allow one value. If two events in different bands lead to the same item, Pellet finds a contradiction and stops. The earliest event is kept. The later `ledTo` stays visible as a statement marked "not used, conflicting start".
- **An unverified quote counts as Uncertain in reasoning**, so an invented quote can never strengthen a conclusion. Its own status is still shown.
- **Pass 2 chooses `statedBy`:** participant or practitioner for their own words, extraction for what the model worked out. Only the reasoner can be `reasoner`.
- **Several ways to the same conclusion:** one statement is kept per rule, with its strongest derivation.
- **Nothing is deleted.** A replaced or withdrawn statement stays, marked not in use, with the reason.
- **Two loop searches.** A property path finds which items are on a loop; fixed-length queries list each loop. A test checks that they agree. Some other ways of writing the path query fail in Owlready2 0.49.
- **Rule bodies are matched with SPARQL in rdflib**, because Owlready2's SPARQL cannot run all of them.
- **Changes between sessions are computed from the two graphs**, not taken from Claude.
- **The ball in the middle is the participant.** The thin lines to it are drawing only, not statements.
- **Vite 6**, because this computer has Node 20.16.
- **The questionnaire has 4 numbered sections**: "emotional state" is part of section 2. The real form was followed.
- **Left out of the filled PDF:** the host's real email, form link and author name.
- **The word "patient"** remains only in the host's prompts and in the French source files, which are kept word for word.
- **P3 is written once**, from the initial cartography.

### How the first version's model was mapped

| First version | Now |
| --- | --- |
| Symptom | BodySymptom or BodyState |
| Emotion | Feeling |
| Cognition | Thought or Belief |
| Behaviour | CopingStrategy or HealthBehaviour |
| Context | SocialContext or Relationship |
| Resource (category) | an item with polarity = resource |
| LifeEvent | Event |
| maintains, triggers | causes, or ledTo from an event |
| supports | eases |
| linkedTo: merger and work pressure | ledTo (merger led to work pressure) |
| linkedTo: father left and "if I let go"; choir stopped and choir; contained anger and jaw tension | dropped: no direction was stated in the sources |
| protectsAgainst: recognised anger and guilt | dropped: a hypothesis with no supporting quote |
| psyche levels, link strength, link certainty | removed; certainty is now on statements |

## Documents and Knowledge

**Documents** shows each source of the participant with the quoted passages highlighted. Each statement can be accepted, rejected (with a reason) or corrected. The least certain come first, the list can be filtered, and several reported facts can be accepted at once. **Show effect** tells what a rejection would change, a missed relation or value can be added with a quote from the document, and **Review results** counts the decisions and exports them as CSV. Accepting only records that it was checked: the status does not change. A rejection or correction is applied on top of the saved graph, which is then reasoned again without calling Claude.

Decisions are saved in `reviews/participant_01.json` (not in Git) and survive `make precompute`. The written cartography is not rewritten, and the next session's prompts (P4) do not see rejections; the decisions still apply to the result.

**Knowledge** is a read-only browser of the shared schema: classes by axis, relations, value lists and the shared rules in plain English. Each class shows its parent in BFO, IAO, MF, MFOEM or OGMS, read from the bridge below, or "left open".

To add a section, create a page in `frontend/src/pages/` and add one line to `frontend/src/sections.ts`.

## Alignment with BFO (branch `bfo-alignment`)

The shared schema is attached to **BFO 2020** (ISO/IEC 21838-2) and to ontologies built on it, through a *bridge* in `backend/onto/bfo/`. The demo pipeline does not load it, so the demo reasons exactly as before.

```
python scripts/check_bfo.py      # mapping table, HermiT check, cross-axis conflicts, writes bfo-bridge.owl
pytest -q tests/test_bfo.py
```

| Our class | Sits under | From |
|---|---|---|
| Participant | object | BFO |
| Event, Session, HealthBehaviour, SocialImpact | process | BFO |
| Belief, CopingStrategy | disposition | BFO |
| BodyState | quality | BFO |
| Relationship | relational quality | BFO |
| Statement · SourceDocument | information content entity · document | IAO |
| Feeling | subjective affective feeling (a process) | MFOEM |
| Thought | mental process | MF |
| BodySymptom · MedicalCondition | symptom · disease | OGMS |
| Item, the three axes, SocialContext, AgeBand, Period, Value | left open on purpose | to discuss |

- To change a mapping, edit `MAPPING` in `backend/onto/bfo/__init__.py`. A test fails if a schema class is missing from it.
- `imports/` holds modules extracted with ROBOT (BOT method) from BFO 2020, IAO, MF, MFOEM and OGMS.
- **Finding:** with BFO, 21 pairs of classes from different axes can no longer sit on the same item (for example BodyState + Feeling: a quality cannot be a process). In the sample data, the only two-axis item (choir: HealthBehaviour + SocialContext) is not one of them. If the bridge is ever loaded into the pipeline, pass 2 must not produce those pairs.

### Open it in Protégé

`python scripts/export_protege.py` writes two single-file ontologies in `export/protege/` (see its README): an *asserted* file to reason on in Protégé with Pellet, and an *inferred* file with every conclusion and the BFO alignment, to browse in WebProtégé.

## Treatments and Dashboard

**Treatments** shows one card per loop that keeps a difficulty going (A → B → A), with its items coloured by axis. Under each loop: the resources that touch it, through an `eases` statement or the rule LO3, and its childhood roots (LO4). **Why?** opens the quotes behind a link, with who said it and how certain it is, and the rule in plain English. Little-used resources (they ease at most one item) are listed apart. The page reads the reviewed graph, so a rejection in Documents shows here on the next load. Nothing is ranked, and the footer says it: the graph suggests, the practitioner decides.

At the top, **Points to work on** is the host's P2 prompt, asked after P1 and after each P4 with the same cache as P3. It is shown as a draft for the practitioner to review, with its badge (live, cached or sample). When a point names an item of the graph, a chip shows where it sits: axis, certainty, loops, resources that ease it, and the quotes behind it. Nothing is extracted from P2: it never reaches the graph.

The practitioner can write a work note on each loop, with a status (idea, trying, set aside). Notes are saved in `reviews/participant_01_plan.json` (not in Git). They are not facts: the reasoner never sees them.

**Dashboard** sums up the participant on one page:

- **Participant**: sessions, items by axis, loops, statements by certainty.
- **Review**: the figures from Review results, with "kept when read" by certainty.
- **Explainability**: for each rule (SWRL and OWL), how many conclusions it made, how many are kept after review, how many **lose a support** (they rest on a rejected or corrected statement), and how many are **fully quoted** (their whole chain ends on quotes found in a document). It compares the saved graph with the reviewed one.
- **Ontology**: classes placed in BFO, and the cross-axis pairs that BFO forbids found on an item of the participant (0 expected).
- **New concepts**: a term the schema lacks can be queued with a quote from a document. It is matched by spelling (`rapidfuzz` token set ratio, no LLM), and only on whole words, so "anger" is never proposed for "dangerous", against the schema classes, the value lists and the labels of the BFO modules, in English and French. French labels for our classes and values, and a short French to English lexicon (30 words at most), are in `backend/concepts_lexicon.yaml`: complete it by hand. The practitioner maps it to a known term, proposes it as a new class under one, or rejects it. Saved in `reviews/participant_01_concepts.json`. The schema is never written: proposed classes are exported as CSV for a person to add in Protégé.

Figures on sample answers describe the method, not Claude, and the page says so.

## Known limits

- One participant and at most three sessions.
- With `live_first`, adding a session asks Claude three long questions, which is slow for a 5-minute talk. `cache_first` is the default.
- Claude's items and wording will differ from the samples, so index values will differ too.

## Repository layout

```
design/screenshots/      host mockup (visual reference)
inputs/                  host materials: prompts (Word), blank N.I.T.R.A. questionnaire
prompts/                 P1 to P5, word for word
rules/                   shared_rules.yaml + rules_smoke_test.py
data/participant_01/     fictional participant: questionnaire.pdf, notes_intake.md, session_02.md, session_03.md (live)
backend/onto/shared/     upper layer, axis modules, value lists, SHACL shapes
backend/onto/            statements: accept, reject, update, compare
backend/reason.py        rules, reasoners, loops, index
backend/                 FastAPI app, LLM pipeline, cache
frontend/                React app
cache/                   saved answers
runtime/                 files written by the running app (safe to delete, then make precompute)
tests/                   automatic tests
docs/                    briefs and screenshots
TALK_TRACK.md            5-minute demo script + jury questions
```

## Scope

| In this demo | Later |
| --- | --- |
| Questionnaire + practitioner notes | Scales, participant journal |
| P1, P3, P4, P5 | P2 (points to work on), AI assistant chat |
| Shared schema, 22 shared rules, SHACL | Alignment with MFOEM (feelings) and ACESO (childhood events) via ROBOT + SSSOM |
| pytest | Full `make check` in CI |

## Privacy

Real participant material is health data under GDPR (article 9). Using it would require:

- explicit consent,
- hosting certified for health data in France (HDS),
- a reviewed policy before any of it is sent to an external LLM API.

None of this is in scope. The demo runs on fictional data only. The participant version is always a draft for the practitioner to review before sharing.
