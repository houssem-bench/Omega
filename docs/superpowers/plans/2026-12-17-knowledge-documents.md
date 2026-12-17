# Knowledge and Documents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn on the Documents and Knowledge sections of the demo: review statements against their source, and browse the shared ontology.

**Architecture:** Saved snapshots stay as Claude produced them. Practitioner decisions are stored apart and applied as an overlay when a snapshot is served, then the existing reasoning runs again. Each new section is one React page listed in a small registry.

**Tech Stack:** Python, FastAPI, Owlready2 0.49, pytest; React 18, TypeScript, Vite 6. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-17-knowledge-documents-design.md`

## Global Constraints

- `owlready2==0.49`. Java on PATH (or `JAVA_EXE` in `.env`, though the smoke test needs PATH).
- Accept never changes a statement's status.
- Nothing may change a host prompt, pass-2 prompt or cache key.
- No statement is ever deleted.
- "participant", never "patient", in code, UI and docs. All UI text in English.
- Fictional data only. Errors reach the page as one plain sentence.
- Work on branch `knowledge-documents`, cut from `schema-v2`. Do not push without asking.
- Tests: `.venv\Scripts\python -m pytest -q tests`. Frontend check: `npm run build` in `frontend/`.

## Review Focus

1. Rejecting an item's only class: its links must leave the graph without a crash (Task 1).
2. A stored decision that no longer matches any statement after a rebuild: ignored, not an error (Task 1).
3. Reasoning fails right after a decision (Java missing): the decision is not kept and the page says why (Task 2).
4. A damaged reviews file: a plain error, never a silent loss of decisions (Task 2).
5. A quote wrapped over two lines or in « »: still highlighted (Task 3).

---

### Task 1: Apply decisions to a graph

**Files:** Create `backend/review.py`, `tests/test_review.py`. Modify `backend/onto/statements.py`.

**Interfaces:**
- Consumes: `st.used`, `st.kind`, `st._problem`, `st._resolve_onsets`, `st.normalise`, `StatementX`.
- Produces:
  - `st.drop_orphans(state: dict, note: str) -> None`, extracted from the end of `st.withdraw`.
  - `review.key(s: dict) -> str`: 16 hex characters of SHA-1 over session, source, subject, predicate, object and `normalise(quote_fr)`.
  - `review.reviewable(s: dict) -> bool`: `statedBy != "reasoner"` and `note` does not start with `"Withdrawal"`.
  - `review.apply(state: dict, decisions: dict[str, dict]) -> dict`: a deep copy; every statement gains `key` and `review` (`None`, `"accept"`, `"reject"`, `"correct"`).
  - A decision is `{"verdict": str, "reason": str, "change": {"object": str, "status": str} | None, "date": str}`.

Rules of `apply`, in statement order:
- reject: `inUse=False`, `note="Rejected by practitioner: <reason>"`.
- If the rejected predicate is a value list or `ageAtEvent`, restore statements noted `"Replaced in <that session>"` for the same subject and predicate, unless they are rejected too.
- correct: mark the original `"Corrected by practitioner"`, then append a copy with the new object and status and `statedBy="practitioner"`. Raise `ValueError(<reason>)` if `st._problem` refuses it, or if a class change would turn an Event into an Item or back.
- After all decisions: `drop_orphans(state, "Not used: rejected in review")`, then `_resolve_onsets`.

- [ ] **Step 1: Write the failing tests**

```python
from backend import review
from backend.onto import statements as st
from test_demo import fact, small

def pick(g, predicate, obj=None):
    return next(s for s in g["statements"] if s["predicate"] == predicate and obj in (None, s["object"]))

def no(g, s, reason="wrong"):
    return {review.key(s): {"verdict": "reject", "reason": reason, "change": None, "date": "2026-01-02"}}

def test_reject_keeps_the_statement_but_drops_the_fact():
    g = small("a type Feeling", "b type Feeling", "a causes b")
    out = review.apply(g, no(g, pick(g, "causes")))
    assert ("a", "causes", "b") not in st.facts(out) and ("a", "causes", "b") in st.facts(g)
    assert pick(out, "causes")["note"] == "Rejected by practitioner: wrong"
    assert len(out["statements"]) == len(g["statements"])

def test_accept_changes_nothing_but_the_mark():
    g = small("a type Feeling", "b type Feeling", fact("a causes b", status="ClinicalHypothesis"))
    d = {review.key(pick(g, "causes")): {"verdict": "accept", "reason": "", "change": None, "date": "x"}}
    s = pick(review.apply(g, d), "causes")
    assert s["review"] == "accept" and s["status"] == "ClinicalHypothesis" and s["inUse"]

def test_rejecting_the_only_class_removes_the_links():
    g = small("a type Feeling", "b type Feeling", "a causes b")
    out = review.apply(g, no(g, next(s for s in g["statements"] if s["subject"] == "b")))
    assert st.items(out) == ["a"] and not [k for k in st.facts(out) if k[1] == "causes"]

def test_rejecting_a_new_value_brings_the_old_one_back():
    old = small("a type Feeling", "a frequency often")
    new = st.update(old, dict(central_core="", entities=[], statements=[fact("a frequency rarely")], withdrawals=[]),
                    "session_02", {"notes_intake": "mot pour mot"}, "2026-02-01")
    out = review.apply(new, no(new, pick(new, "frequency", "rarely")))
    assert st.value(out, "a", "frequency") == "often"

def test_correction_is_a_new_practitioner_statement():
    g = small("a type Feeling", "a intensity mild")
    d = {review.key(pick(g, "intensity")): {"verdict": "correct", "reason": "", "date": "x",
                                            "change": {"object": "severe", "status": "ReportedFact"}}}
    out = review.apply(g, d)
    assert st.value(out, "a", "intensity") == "severe" and pick(out, "intensity", "severe")["statedBy"] == "practitioner"
    assert pick(out, "intensity", "mild")["note"] == "Corrected by practitioner"

def test_a_decision_that_matches_nothing_is_ignored():
    g = small("a type Feeling")
    out = review.apply(g, {"0" * 16: {"verdict": "reject", "reason": "x", "change": None, "date": "x"}})
    assert st.items(out) == ["a"]
```

- [ ] **Step 2:** Run `.venv\Scripts\python -m pytest -q tests/test_review.py`. Expected: fails, no module `backend.review`.
- [ ] **Step 3:** Implement the interfaces above.
- [ ] **Step 4:** Run the whole suite. Expected: all pass.
- [ ] **Step 5:** Commit: `add practitioner decisions on statements`.

### Task 2: Store decisions and serve the reviewed graph

**Files:** Modify `backend/review.py`, `backend/config.py`, `backend/main.py`, `backend/pipeline.py`, `tests/conftest.py`, `.gitignore`. Test `tests/test_review.py`.

**Interfaces:**
- Produces:
  - `config.REVIEWS = ROOT / "reviews"` (add `reviews/` to `.gitignore`).
  - `review.load(pid) -> dict[str, dict]` (no file: `{}`; damaged: `PipelineError("The saved review decisions are damaged: reviews/<pid>.json")`), `review.save(pid, decisions)` (write to a temp file, then replace).
  - `review.effective(pid: str, session: str) -> dict | None`: with no decisions, returns `pipeline.load(pid, session)` unchanged. Otherwise applies them, reruns `reason.analyse`, recomputes `diff` against the previous session's effective snapshot, and replaces the local steps in `trace` (keeps steps with a `prompt`, and "PDF parse"). Memoised on (pid, session, snapshot mtime, decisions).
  - `review.decide(pid: str, key: str, verdict: str, reason: str = "", change: dict | None = None) -> dict` returning `{"index": {session: value}}`. `verdict` is `accept`, `reject`, `correct` or `undo`. `reject` needs a reason, `correct` needs a change. Unknown key: `KeyError`. If any reasoning step is not ok, restore the previous decisions and raise `PipelineError` naming the step.
  - `pipeline.compare(prev: dict, graph: dict, analysis: dict) -> dict`, moved out of `run_session`.

`main.snap()` and `GET /participants/{pid}` read through `review.effective`. `pipeline.add_session` keeps reading the raw snapshot, so the P4 and pass-2 prompts do not change.

Endpoint: `POST /participants/{pid}/reviews`, body `{key, verdict, reason?, change?}`. 404 unknown key, 400 invalid, 409 while `BUSY` is held.

- [ ] **Step 1:** In `tests/conftest.py`, add an autouse fixture that points `config.REVIEWS` at `tmp_path`.
- [ ] **Step 2: Write the failing tests** (they use the existing `demo` fixture)

```python
def causes_key(pid):
    g = review.apply(pipeline.load(pid, "session_02")["graph"], {})
    return next(s["key"] for s in g["statements"]
                if (s["subject"], s["predicate"], s["object"]) == ("anxiety", "causes", "poor_sleep"))

def test_rejection_reaches_loops_and_survives_a_reload(demo):
    pid = pipeline.PARTICIPANT
    before = review.effective(pid, "session_02")["analysis"]["loops"]
    review.decide(pid, causes_key(pid), "reject", "not said")
    after = review.effective(pid, "session_02")["analysis"]["loops"]
    assert len(after) < len(before) and review.load(pid)
    assert pipeline.load(pid, "session_02")["analysis"]["loops"] == before   # raw snapshot untouched
    review.decide(pid, causes_key(pid), "undo")
    assert review.effective(pid, "session_02")["analysis"]["loops"] == before

def test_failed_reasoning_keeps_no_decision(demo, monkeypatch):
    pid = pipeline.PARTICIPANT
    bad = {"steps": [{"name": "Pellet + shared rules", "ok": False, "ms": 0, "result": {}}],
           "inferred": [], "loops": [], "under_used": [], "central": None, "index": None}
    monkeypatch.setattr(reason, "analyse", lambda *a, **k: copy.deepcopy(bad))
    with pytest.raises(pipeline.PipelineError, match="Pellet"):
        review.decide(pid, causes_key(pid), "reject", "x")
    assert review.load(pid) == {}

def test_damaged_reviews_file_is_reported():
    (config.REVIEWS / "participant_01.json").write_text("{", encoding="utf-8")
    with pytest.raises(pipeline.PipelineError, match="damaged"):
        review.load("participant_01")
```

- [ ] **Step 3:** Run them. Expected: fail on missing `effective`.
- [ ] **Step 4:** Implement, then run the whole suite. Expected: all pass.
- [ ] **Step 5:** Commit: `serve the reviewed graph`.

### Task 3: Documents API

**Files:** Create `backend/documents.py`. Modify `backend/main.py`. Test `tests/test_documents.py`.

**Interfaces:**
- Consumes: `review.effective`, `review.apply`, `review.reviewable`; `snap["sources"]`.
- Produces:
  - `documents.segments(text: str, quotes: dict[str, str]) -> list[dict]`: `[{"text": str, "ids": list[str]}]` covering the NFC text in order. Segments, not offsets, so the browser never counts characters.
  - `GET /participants/{pid}/documents` → `[{id, name, statements, reviewed, unverified}]` from the latest session. Names: Questionnaire, Intake notes, Session 2 notes, Session 3 notes.
  - `GET /participants/{pid}/documents/{doc}` → `{id, name, segments, statements, unlocated}`; 404 unknown doc. Each statement is the stored one plus `subject_label`, `object_label`, `options: [{id, label}]` (allowed corrected objects; empty for `ageAtEvent`).

Matching must follow `st.normalise` (case, quote marks, spacing) while remembering where each kept character came from:

```python
def _flat(text: str) -> tuple[str, list[int]]:
    out, at, space = [], [], True
    for i, c in enumerate(text):
        if c.isspace() or c in '«»"“”*':
            if not space:
                out.append(" "); at.append(i); space = True
            continue
        for low in ("'" if c == "’" else c.lower()):
            out.append(low); at.append(i)
        space = False
    return "".join(out), at
```

- [ ] **Step 1: Write the failing tests**

```python
def test_quote_is_found_across_lines_and_guillemets():
    text = "Elle dit : « je ne dors\nplus » depuis mai."
    parts = documents.segments(text, {"s1": "je ne dors plus"})
    assert "".join(p["text"] for p in parts) == text
    assert [p["text"] for p in parts if p["ids"] == ["s1"]] == ["je ne dors\nplus"]

def test_overlapping_quotes_share_a_segment():
    parts = documents.segments("un deux trois", {"a": "un deux", "b": "deux trois"})
    assert next(p for p in parts if p["text"] == "deux")["ids"] == ["a", "b"]

def test_documents_api(demo):
    web = TestClient(app, raise_server_exceptions=False)
    base = "/participants/participant_01/documents"
    ids = [d["id"] for d in web.get(base).json()]
    assert ids[:2] == ["questionnaire", "notes_intake"]
    doc = web.get(f"{base}/notes_intake").json()
    shown = {i for p in doc["segments"] for i in p["ids"]}
    assert shown and shown | set(doc["unlocated"]) == {s["id"] for s in doc["statements"]}
    assert web.get(f"{base}/nope").status_code == 404
```

- [ ] **Step 2:** Run them. Expected: fail, no module `backend.documents`.
- [ ] **Step 3:** Implement, then run the whole suite. Expected: all pass.
- [ ] **Step 4:** Commit: `add documents api`.

### Task 4: Section registry and Documents page

**Files:** Create `frontend/src/sections.ts`, `frontend/src/pages/Documents.tsx`. Modify `frontend/src/App.tsx`, `api.ts`, `types.ts`, `styles.css`.

**Interfaces:**
- Produces:
  - `type PageProps = { person: Person; onChanged: () => void }`
  - `export const SECTIONS: Record<string, React.ComponentType<PageProps>>` keyed by the menu label (`Documents`, later `Knowledge`). Teammates add one line each.
  - `api.documents()`, `api.document(id)`, `api.review(body)`; types `DocSummary`, `DocDetail` matching Task 3.

`App.tsx`: add `section` state (default `Participants`). A menu button is enabled when it is `Participants` or a key of `SECTIONS`. Other sections replace the two tabs' content below the header. `onChanged` calls `refresh()` and bumps a counter added to the graph effect's dependencies.

Page layout: document list left; text in the middle with highlighted segments (`<mark>`); statements right. Clicking a highlight selects its statements, and clicking a statement scrolls to its highlight. Each statement shows the sentence (`say`), French quote and translation, who, status, and buttons Accept, Reject (reason required), Correct (object and status selects from `options`), Undo. Unlocated statements are listed under "Quote not found in this document". A notice reads: "Reviews change the graph and index. The written cartography is not rewritten." Disable the buttons while a request runs and show its error sentence.

- [ ] **Step 1:** Add types and API calls.
- [ ] **Step 2:** Add the registry and wire `App.tsx`.
- [ ] **Step 3:** Write the page, reusing the `card`, `st`, `mini` and `error` styles.
- [ ] **Step 4:** `npm run build`. Expected: no type errors.
- [ ] **Step 5:** Run `.venv\Scripts\python scripts\precompute.py`, then `scripts\dev.py`. In the browser: reject "anxiety causes poor sleep", return to Participants and see the loop gone; undo and see it back; check the console has no errors.
- [ ] **Step 6:** Commit: `add documents section`.

### Task 5: Knowledge API

**Files:** Create `backend/knowledge.py`, `tests/test_knowledge.py`. Modify `backend/main.py`.

**Interfaces:**
- Produces: `GET /knowledge?session=` → `knowledge.describe(snap: dict) -> dict`:
  - `axes: [{id, name, colour, classes: [{name, definition, items: [label], alignment: {term, kind} | null}]}]`
  - `defined: [{name, definition, items}]` for Resource and HighBurden
  - `relations: [{name, from, to, meaning, inferred}]`
  - `values: {list: [value]}`, `rules: [{id, family, cap, sentence, swrl}]`

Alignments, the only ones that exist today: `Feeling` → "MFOEM:000006 subjective affective feeling" (broader term); `BodyState` → "BFO:0000019 quality" (parent category, provisional).

`SENTENCES` (rule id → text):

| Id | Sentence |
|---|---|
| AB1–AB4 | An event at age 5–9 / 10–14 / 15–19 / 20–24 is placed in that age band. |
| AB5 | An event at age 25 or over is placed in the 25+ band. |
| PE1 / PE2 / PE3 | An event before 15 / from 15 to 19 / from 20 belongs to childhood / adolescence / adulthood. |
| IN1 / IN2 | What an event led to takes the event's age band / period. |
| TE1 | An event in an earlier age band comes before one in a later band. |
| TE2 | An event at a younger age comes before one at an older age. |
| LO1 | Two things that cause each other form a mutual loop. |
| LO2 | Something that ends up causing itself is in a loop. |
| LO3 | A resource that eases something in a loop is relevant to that loop. |
| LO4 | Something from childhood that causes an item in a loop is a childhood root of it. |
| XA1–XA6 | A direct cause from the social / social / mental / mental / physical / physical axis to the mental / physical / social / physical / social / mental axis is a cross-axis link. |

Grouped rows expand to one sentence per id, taking the slash-separated words in order.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_rule_and_class_is_described():
    assert set(knowledge.SENTENCES) == {r["id"] for r in reason.load_rules()}

def test_knowledge_api(demo):
    k = TestClient(app).get("/knowledge").json()
    classes = {c["name"]: c for a in k["axes"] for c in a["classes"]}
    assert set(classes) == set(sh.CLASSES) and all(c["definition"] for c in classes.values())
    assert classes["Feeling"]["items"] and classes["Feeling"]["alignment"]["term"].startswith("MFOEM")
    assert len(k["rules"]) == 22 and {r["name"] for r in k["relations"]} >= set(sh.RELATIONS)
```

- [ ] **Step 2:** Run them. Expected: fail, no module `backend.knowledge`.
- [ ] **Step 3:** Implement, then run the whole suite. Expected: all pass.
- [ ] **Step 4:** Commit: `add knowledge api`.

### Task 6: Knowledge page and notes

**Files:** Create `frontend/src/pages/Knowledge.tsx`. Modify `sections.ts`, `api.ts`, `types.ts`, `styles.css`, `README.md`.

**Interfaces:** Consumes `PageProps` and Task 5's response. Produces `api.knowledge()`, type `Knowledge`, and the `Knowledge` line in `SECTIONS`.

Page: tabs Classes, Relations, Value lists, Rules. Classes are grouped in three axis columns with the axis colour; a class shows its definition, alignment and the participant's items. Rules show the sentence, the status cap, and the SWRL text in a `<details>`.

- [ ] **Step 1:** Add type, API call, page and registry line.
- [ ] **Step 2:** `npm run build`. Expected: no type errors.
- [ ] **Step 3:** In the browser, open each tab at 1280 px wide: no overlap, no console errors.
- [ ] **Step 4:** In `README.md`, describe both sections, the reviews file, and that P4 does not see rejections.
- [ ] **Step 5:** Run the whole suite, then commit: `add knowledge section`.
