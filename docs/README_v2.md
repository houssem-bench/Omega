# Project 1984: first demo

PFE 2026–2027 · ISEP · host company: Omega Human

Project 1984 is the ontology layer behind Omega Human's dynamic clinical cartography. A practitioner's material about a participant goes through the host's LLM prompts: the N.I.T.R.A. intake questionnaire, then session notes. The result is turned into **statements** in a **personal graph** built on a **shared schema**, with three axes (social, mental, physical). Owlready2 reasons over the graph with shared rules, and the result drives an interactive graph for the practitioner.

> **Fictional data only.** Every participant, questionnaire and session note in this repo is invented. See [Privacy](#privacy).

## What the demo shows (≈ 5 min)

1. **Input:** a filled N.I.T.R.A. questionnaire (PDF, French) and the practitioner's intake notes.
2. **Initial cartography:** the host's prompt P1 writes the expert cartography. Our second pass turns it into statements.
3. **One input, three axes:** for example, "parents' separation" led to a family change (social) and a fear of abandonment (mental). That fear causes anxiety (mental), which causes poor sleep (physical).
4. **Graph + insights:** nodes coloured by axis, with three insights (central item, critical loop, under-used resource) and an experimental index.
5. **Live update:** a new session note is added. P5 reads the session, P4 updates the cartography, the graph is rebuilt, and the app shows a diff.
6. **Participant version:** P3 gives a plain-language draft, which the practitioner must review before sharing.
7. **"How it works" tab:** the prompts, the statements, SHACL, the reasoners, the rules that fired with their resulting status, the SPARQL loop query and the index.

The app and all outputs are in English. The inputs stay in French.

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
PDF parse ─► P1 (host prompt, verbatim) ─► pass 2 (our extraction) ─► statements ─► personal graph
   ─► SHACL ─► HermiT ─► Pellet + shared rules ─► reasoner statements ─► SPARQL loops ─► close_world ─► centrality ─► index ─► UI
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

The axis class list is a first proposal, to review.

**Statements.** Every fact records:
- who stated it: participant, practitioner, extraction or reasoner;
- its status: reported fact, reasonable inference, clinical hypothesis or uncertain;
- its source document, session, and French quote with an English translation.

A quote the code can't find in the source is flagged *unverified*, never dropped.

## Shared rules

All 22 rules are in [`rules/shared_rules.yaml`](rules/shared_rules.yaml). They were tested with Owlready2 0.49, Pellet and Java 21 ([`rules/rules_smoke_test.py`](rules/rules_smoke_test.py)).

| Family | What it infers | Reasoner | Status of the result |
| --- | --- | --- | --- |
| Age bands, periods | band and period from age | Pellet | same as the input |
| Inheritance | everything an event *led to* takes the event's band and period | Pellet/HermiT | same as the input |
| Event order | before/after, from exact ages or from bands | Pellet | same as the input |
| Loops | mutual loops, items in a loop, resources relevant to a loop, childhood roots of a loop | Pellet | at most inference, or hypothesis for childhood roots |
| Cross-axis | direct `causes` links between two different axes | Pellet | at most hypothesis |

Two defined classes are classified by HermiT: *Resource* (polarity = resource) and *HighBurden* (severe, or moderate and often). Everything the reasoner infers is stored as a statement stated by the reasoner, linked to the statements it was derived from.

## Stack

- **Backend:** Python 3.11+, FastAPI, Owlready2 (0.49 with Java 21, or the latest with Java 25), pySHACL, networkx, Anthropic SDK, pdfplumber.
- **Frontend:** React, Vite, TypeScript, react-force-graph (3D/2D).
- **Tests:** pytest.

## Repository layout

```
design/screenshots/      host mockup (visual reference)
inputs/                  host materials: PROMPTS_CARTO.docx, blank N.I.T.R.A. questionnaire
prompts/                 P1–P5, extracted verbatim
rules/                   shared_rules.yaml + rules_smoke_test.py
data/participant_01/     fictional participant: questionnaire.pdf, notes_intake.md, session_02.md, session_03.md (live)
backend/onto/shared/     upper layer, axis modules, value lists, SHACL shapes
backend/                 FastAPI app, LLM pipeline, reasoning, cache
frontend/                React app
TALK_TRACK.md            5-minute demo script + jury Q&A
```

## Run

```bash
cp .env.example .env              # add ANTHROPIC_API_KEY and LLM_MODEL
python rules/rules_smoke_test.py  # checks Java + Pellet + the rules
make precompute                   # P1, P3, session 02, and cache warm-up for session 03
make dev                          # backend :8000 · frontend :5173
pytest
```

**Offline rehearsal:** leave `ANTHROPIC_API_KEY` empty. Every LLM step is then served from the cache, with a "cached" badge.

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
