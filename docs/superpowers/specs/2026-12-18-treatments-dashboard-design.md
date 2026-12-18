# Design: Treatments and Dashboard sections

18 December 2026. Status: approved; amended the same day to add P2 and French matching.

## Intent

Two more sections of Aude's mockup, built on the reviewed graph from Documents.

- **Treatments (Traitements)**: for each loop that keeps a difficulty going, show the resources that touch it and why the graph says so. The practitioner decides what to work on.
- **Dashboard (Tableau de bord)**: one page that sums up the participant, the review, how explainable the inferences are, and how the schema sits in BFO.

Before that, Knowledge shows each class's BFO parent from the bridge in `backend/onto/bfo/`.

## Goals

- Knowledge reads its alignments from `bfo.MAPPING`. A class with no parent shows "left open".
- One card per loop (A → B → A), with its items and their axis, the resources that touch it, and its childhood roots.
- "Why?" on each link: the source quotes with their status and who stated them, and the rule as a plain sentence.
- A rejection in Documents changes Treatments and Dashboard on the next load.
- The practitioner can write a work note per loop, with a status. It survives a restart.
- Dashboard: counts, review rates by certainty, explainability per rule, BFO coverage, the concept queue.
- Explainability (task 10): per rule, how many inferences it made, how many lose a support once rejections apply, how many rest only on checked quotes.
- A term the schema lacks can be queued, matched against known labels, and mapped, proposed as a child, or rejected.

## Not doing

- Ranking resources or loops into an order of care.
- Any call to Claude other than the host's P2 prompt. No RAG, no embeddings.
- Editing the OWL schema from a page. A proposed child class is exported for review in Protégé.
- Monitoring, Alerts, Settings, age bands, Allen's interval logic.
- Changing Guilhem's files, except `knowledge.py` for the BFO column.

## Must never happen

- The page reads as a prescription. No "recommended", "should", "best treatment". A fixed footer says: "Suggestions from the graph. The practitioner decides; nothing here is a prescription."
- A work note or a concept decision reaches the reasoner or changes a fact.
- A weight or the index is read by OWL or SWRL. Loop strength may set the order of cards; it is not shown as a score.
- P1, P3, P4, P5, a pass-2 prompt or their cache keys change. A test pins the keys of P1, P3, P4 and P5.
- P2's answer feeds the graph or the reasoner. It is a draft for the practitioner, shown as such.
- `reviews/` or `.env` is committed.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. Read-only views over `review.effective` (chosen).** New modules read the effective snapshot and shape it. Notes and concepts live in their own files in `reviews/`. | No change to the pipeline or to the overlay. Each request reasons again only if the memo misses, as Documents does today. |
| B. Store treatment links as new statements. | Would let the reasoner use them, which is exactly what must not happen. |
| C. Compute explainability inside `reason.analyse`. | Touches the shared pipeline for a report figure. |

## How it works

### Knowledge (step 1)

- `ALIGNMENTS` is replaced by a lookup in `bfo.MAPPING`: `{"term": "<prefix>:<id> <label>", "kind": "parent category", "why": ...}`, or `{"term": "left open", ...}` when the value is `None`.
- Feeling still shows MFOEM 000006 subjective affective feeling, as before.
- Importing `bfo` loads nothing: it only reads the dict, HermiT does not run.

### Treatments (step 2)

`backend/treatments.py`, `GET /participants/{pid}/treatments`. Reads the latest effective version.

- Loops come from `analysis.loops` (SPARQL cycles of length 2 to 5), in their current order.
- A resource touches a loop when an inferred `relevantToLoop` or an in-use `eases` statement points at one of its items.
- A childhood root is an inferred `childhoodRootOf` whose object is on the loop.
- "Under-used" resources come from `analysis.under_used` (the close_world step: eases at most one item).
- The chain of a link is followed through `derivedFrom` down to the statements with a quote. Each gives `quote_fr`, `status`, `statedBy`, `source`, `verified`. The rule gives its id and its sentence from `knowledge.SENTENCES`.
- A work note: `{"loop": [items], "text": str, "status": "idea" | "trying" | "set aside", "date": str}`, keyed by the loop's item ids. Stored in `reviews/<pid>_plan.json`, written the same safe way as `review.save`. A note whose loop no longer exists stays in the file and is listed as "loop no longer in the graph".

### P2: points to work on (amendment)

- `prompts.p2(cartography)`, built like P3: the cartography first, then `prompts/p2_points.md` word for word, then the English line.
- The pipeline asks it after P1 and after each P4, through `run.ask`, with the same cache as P3. `make precompute` fills it; `make samples` writes a sample answer per version for offline runs.
- The answer is saved in the snapshot as `points`. Nothing is extracted from it.
- Treatments shows it first, with its badge (live, cached, sample) and "Draft: practitioner review required".
- Each point is split from the text by its bullets and headings. An item whose label appears in the point as whole words (case and accents ignored) is anchored: its axis, its strongest status, the loops it is on, the resources that ease it, and the quotes behind its class.
- A version saved before P2 existed has no `points`; the page asks for `make precompute`.

### Dashboard (step 3)

`backend/dashboard.py`, `GET /participants/{pid}/dashboard`.

1. **Participant**: sessions, items per axis, loops, in-use statements per status (reasoner statements apart).
2. **Review**: `results.summary(pid)` as it is. "Kept when read" per certainty, as the Results table defines it: accepted / (accepted + rejected + corrected), bulk accepts left out; "—" when nothing was read.
3. **Explainability**: analyse the raw latest snapshot and the effective one. For each rule: inferences in the raw graph; those absent from the effective graph or whose chain contains a rejected or corrected statement ("lose a support"); those whose whole chain ends on statements with `verified` true and in use ("fully quoted").
4. **Ontology**: mapped classes / all classes from `MAPPING`. The 21 forbidden pairs from `multi_axis_conflicts()` are computed once per process (HermiT, a few seconds) and matched against each item's classes. Expected: 0.
5. **New concepts**: pending, mapped, proposed as child, rejected.

When the trace carries a `sample` badge, the page repeats Guilhem's warning: "the figures do not measure Claude".

### New concepts (step 4, if time allows)

`backend/concepts.py`, `GET` and `POST /participants/{pid}/concepts`.

- Input: term, quote, document. The quote must be in the document, as for an added fact.
- Candidates: `rapidfuzz.fuzz.token_set_ratio` against class names, value labels, and the labels of the BFO, IAO, MF, MFOEM and OGMS modules, kept only when they share a whole word with the term (`\b` regex, accents and case ignored, words of 3 letters or more). Top 3 with their score, one per id; there may be none.
- French (amendment): the `@fr` texts of the imports (MFOEM keeps translations in an annotation, not only in `rdfs:label`), French labels for the schema classes and values, and a French to English lexicon of 30 words at most. All three live in `backend/concepts_lexicon.yaml`, edited by hand. Accents and case are ignored. A candidate found through the lexicon says so ("via angoisse = anxiety").
- Decision: `map` (term = class X, kept as a lexicon entry), `child` (proposed subclass of X), `reject`. Stored in `reviews/<pid>_concepts.json`.
- `GET /participants/{pid}/concepts/export` lists proposed children for Protégé. The schema files are never written.
- UI: a small form in Dashboard card 5.

### Frontend

- `pages/Treatments.tsx` and `pages/Dashboard.tsx`, one line each in `sections.ts`.
- Same visual style and axis colours as the other pages. Text in English.

## Left to the builder

Layout, wording outside the footer, endpoint field names.

## Known limits

- P2 anchors are lexical: a point that paraphrases an item ("sleeping badly" for Poor sleep) is not anchored.
- One participant. The figures are on sample answers, so they describe the method, not Claude.
- Resources are linked only through `eases` and the rules. A resource the participant uses without an `eases` statement does not show.
- Explainability compares the raw and the reviewed graph. It does not tell whether an unreviewed statement is right.
- Fuzzy matching is lexical: "troubles du sommeil" finds BodyState, but a synonym outside the lexicon finds nothing. Only whole words count, so "anger" is never found inside "dangerous", but a plural or another form of a word ("problem" for "problems") is missed too.
- A mapped term stays in `reviews/`. The extraction prompts do not read it, so the next session does not learn it: changing a prompt would break the offline cache.
- SocialContext, AgeBand, Period, Value and the axis classes are still left open in BFO.
- No login, so notes and concept decisions are not signed.
