# Treatments and Dashboard Implementation Plan

**Goal:** Turn on the Treatments and Dashboard sections, and show BFO parents in Knowledge.

**Architecture:** Read-only views over `review.effective`. Nothing changes in the pipeline, the overlay or the reasoner. Work notes and concept decisions are stored apart in `reviews/`, never as facts.

**Tech Stack:** Python, FastAPI, Owlready2 0.49, pytest; React 18, TypeScript, Vite 6. One new dependency, `rapidfuzz`, in task 7 only.

**Spec:** `docs/superpowers/specs/2026-12-18-treatments-dashboard-design.md`

## Global Constraints

- Branch `treatments-dashboard`, cut from `origin/knowledge-documents`, with the two BFO patches on top.
- No call to Claude except the host's P2 (amendment, task 9). P1, P3, P4, P5 and their cache keys never change.
- Weights and the index stay out of OWL and SWRL. Loop strength sets the order of cards; it is not shown.
- No "recommended" or "should" anywhere in the UI. The Treatments footer is fixed text.
- Never commit `.env` or `reviews/`. Fictional data only.
- One task = one commit, lower-case imperative message. `make test` passes at each commit.
- Guilhem's files are left alone, except `backend/knowledge.py` in task 1.

## Review Focus

1. A rejection in Documents removes a loop or a resource link from Treatments (task 2).
2. A chain through `derivedFrom` that points at another inference is followed down to quoted statements, without looping forever (task 2).
3. A damaged `_plan.json` or `_concepts.json`: a plain error, never a silent loss (tasks 3, 7).
4. Explainability counts: with no decision that changes a fact, nothing loses a support (task 5).
5. `multi_axis_conflicts()` runs at most once per process (task 5).

---

### Task 1: BFO parents in Knowledge

**Files:** Modify `backend/knowledge.py`, `tests/test_knowledge.py`.

- Replace `ALIGNMENTS` with `alignment(name) -> dict` built from `bfo.MAPPING`: `{"term": "BFO:0000030 object", "kind": "parent in BFO"}`; `{"term": "left open", "kind": "not attached to BFO yet"}` for `None`.
- Feeling keeps `"MFOEM:000006 subjective affective feeling"`.
- Test: every axis class has an alignment; Feeling starts with `MFOEM`; SocialContext is `left open`.
- Commit: `show bfo parents in knowledge`.

### Task 2: Treatments API

**Files:** Create `backend/treatments.py`, `tests/test_treatments.py`. Modify `backend/main.py`.

- `chain(snap, statement_id) -> list[dict]`: walks `derivedFrom` with a seen set; returns source statements (`quote_fr`, `status`, `statedBy`, `source`, `verified`, `inUse`, `review`).
- `link(snap, s) -> dict`: `{subject, predicate, object, rule, sentence, quotes}`; `sentence` from `knowledge.SENTENCES`, `None` for an asserted statement.
- `for_participant(pid) -> dict`: latest effective version; `{"loops": [{"id", "items": [{id, label, axis}], "resources": [link], "roots": [link], "note"}], "under_used": [...], "sample": bool}`.
- `GET /participants/{pid}/treatments`.
- Tests: the sample graph has a checking ↔ poor_sleep loop with an LO1 chain; every quote is non-empty; rejecting a statement under a loop removes that loop.
- Commit: `add treatments api`.

### Task 3: Work notes

**Files:** Create `backend/plan.py`, add to `tests/test_treatments.py`. Modify `backend/main.py`, `backend/treatments.py`.

- `reviews/<pid>_plan.json`: `{loop_id: {"loop": [...], "text", "status", "date"}}`. `loop_id` = items joined by `>`. Date as ISO `YYYY-MM-DD`.
- `load`, `save` (temp file then replace), `note(pid, loop, text, status)`; empty text removes the note.
- `PUT /participants/{pid}/treatments/notes`. Statuses: `idea`, `trying`, `set aside`.
- Treatments lists notes whose loop is gone as `orphans`.
- Tests: saved and read back; a damaged file raises `PipelineError`; a note does not change the effective graph.
- Commit: `add work notes on loops`.

### Task 4: Treatments page

**Files:** Create `frontend/src/pages/Treatments.tsx`. Modify `sections.ts`, `api.ts`, `types.ts`, `styles.css`.

- One card per loop: `A → B → A`, items coloured by axis, resources and roots under it, "Why?" opens quotes and rule sentence.
- Note box with status select. Under-used resources in a side card.
- Fixed footer text from the spec.
- Check: `npm run build`.
- Commit: `add treatments section`.

### Task 5: Dashboard API

**Files:** Create `backend/dashboard.py`, `tests/test_dashboard.py`. Modify `backend/main.py`.

- `participant(snap)`, `review_rates(summary)`, `explainability(raw, effective)`, `ontology(snap)` with a cached `forbidden_pairs()`, `concepts(pid)` (zeros until task 7).
- `explainability`: per rule `{rule, sentence, made, lose_support, fully_quoted}`, plus totals.
- `GET /participants/{pid}/dashboard`.
- Tests: no decisions → `lose_support` all 0; one rejection under an LO1 inference → LO1 `lose_support` ≥ 1; coverage = mapped / len(MAPPING); conflicts = [].
- Commit: `add dashboard api`.

### Task 6: Dashboard page

**Files:** Create `frontend/src/pages/Dashboard.tsx`. Modify `sections.ts`, `api.ts`, `types.ts`, `styles.css`.

- Five cards from the spec. Sample warning when `sample`.
- Commit: `add dashboard section`.

### Task 7: New concepts (if time allows)

**Files:** Create `backend/concepts.py`, `tests/test_concepts.py`. Modify `backend/main.py`, `requirements.txt`, `Dashboard.tsx`.

- Labels: schema class names, value labels, `rdfs:label` of the import modules (read once with rdflib).
- `propose(pid, term, quote, document)`, `decide(pid, id, verdict, target)`, `export(pid)`.
- Tests: "sommeil" proposes a sleep-related candidate first; the quote must be in the document; the schema files are unchanged after a `child`.
- Commit: `add new concepts queue`.

### Task 8: Finish

- README section "Treatments and Dashboard"; `docs/screenshots/treatments.png`, `dashboard.png`.
- `make test`, `npm run build`. Push, draft PR to `knowledge-documents`.
- Commit: `document treatments and dashboard`.

### Task 9 (amendment): P2 points to work on

**Files:** Modify `backend/llm/prompts.py`, `backend/pipeline.py`, `scripts/make_samples.py`, `scripts/samples.json`, `backend/treatments.py`, `Treatments.tsx`. Create `tests/test_p2.py`, three sample answers in `cache/`.

- Tests: P1/P3/P4/P5 keys pinned to their values before the change; P2 key stable; P2 served offline after P1 and each P4; points anchored in the graph.
- Commit: `add p2 points to work on in treatments`.

### Task 10 (amendment): French matching for new concepts

**Files:** Create `backend/concepts_lexicon.yaml`. Modify `backend/concepts.py`, `tests/test_concepts.py`.

- `@fr` labels from the imports, French labels for the schema classes, a hand-kept French to English lexicon (30 entries at most).
- Test: "sommeil" finds a sleep-related candidate.
- Commit: `match new concepts in french`.
