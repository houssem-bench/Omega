Build a working first demo of my school project, "Project 1984" (PFE, ISEP), in this empty folder. I'll present it live in about 5 minutes, alone and in English, to my tutors and jury, who are technical. The host company is Omega Human. Its product helps a practitioner turn a participant's questionnaire and session notes into a dynamic clinical "cartography" (a map of the case) shown as a graph. My project is the ontology layer underneath, built with Owlready2: a shared schema, plus one personal graph per participant.

Use "participant", never "patient", in the code, UI and docs.

## Files I've put in this folder (read them all first)
- design/screenshots/omega_mockup.jpg: the host's AI-made mockup of the dashboard. This is the visual reference.
- inputs/PROMPTS_CARTO.docx: the host's five LLM prompts, in French: P1 initial cartography, P2 points to work on, P3 participant version, P4 cartography update, P5 single-session reading.
- inputs/NITRA_questionnaire_blank.pdf: the host's blank intake questionnaire, in French (Google Forms export, 15 pages).
- rules/shared_rules.yaml: OUR shared SWRL rules (22 rules, already tested), with the reasoner each one needs, its status cap and the expected results.
- rules/rules_smoke_test.py: a reference test that runs those rules on a mini-schema. Keep it passing.
- README.md: the project summary. Keep it, and update it as you build.

## Before writing code
1. Describe the mockup back to me in a few lines: layout, colours, typography, components. Match it closely, EXCEPT that graph colours follow our three axes (see UI).
2. Extract the five prompts from the .docx VERBATIM into prompts/p1_initial.md … prompts/p5_session.md. Keep the [placeholders]. Don't edit or translate them.
3. Check my machine: OS, Python 3.11+, Node 20+, `java -version`. Owlready2 0.50/0.51 bundle a Pellet that needs Java 25. If Java is older than 25, pin owlready2==0.49, which is verified with Java 21. Run `python rules/rules_smoke_test.py` and show me the output before going further.

## Decisions already made (don't revisit)
- Language: the app and all generated outputs are in ENGLISH. The inputs are in FRENCH. The host's prompts are sent in French, VERBATIM, followed by a single added line: "Rédige l'intégralité de ta réponse en anglais." Evidence quotes keep the original French plus an English translation.
- Features: P1 initial cartography → graph; P5 + P4 after each follow-up session (the "dynamic" part); P3 participant version. Out of scope: P2, the AI assistant chat, scales and the participant journal (these come later).
- LLM → graph in TWO PASSES: pass 1 runs the host prompt unchanged and gives the text cartography; pass 2 is OUR structured-extraction prompt (in English), which turns the pass-1 text + sources into statements for the ontology.
- Fallback: if the Claude API fails, serve cached results (keyed by a hash of prompt + inputs + model) with a visible "cached" badge.
- Score: the mockup's "/100 score" becomes an experimental index computed from the graph. Label it "Experimental, not a clinical measure". No diagnosis is ever generated. The mockup's diagnosis field becomes "Central-core hypothesis" (P1 section II, one or two sentences).
- Stack: backend/ = FastAPI + Owlready2 (pinned) + pySHACL + networkx + Anthropic Python SDK + pdfplumber; frontend/ = React + Vite + TypeScript + react-force-graph (3D default, 2D toggle). One command starts both. Ports: 8000 and 5173. .env.example with ANTHROPIC_API_KEY and LLM_MODEL; never commit .env.
- Data: FICTIONAL ONLY, with a "Fictional demo data" banner. Invent names; don't reuse the mockup's.

## Ontology: shared schema (backend/onto/shared/) + personal graphs
Follow this structure, which is my design:

**Upper layer:** Participant, Event, Item (anything that sits on an axis), Statement, AgeBand, Period, Session, SourceDocument, plus value lists. Participant, Event, Item, AgeBand, Period and the value lists are pairwise disjoint.

**Three axis modules,** one file each. Item subclasses are not disjoint across axes, so an item may sit on two axes.

| Axis | Colour | Classes |
| --- | --- | --- |
| SocialItem | orange | SocialImpact, Relationship, SocialContext |
| MentalItem | blue | Feeling, Thought, Belief, CopingStrategy |
| PhysicalItem | green | BodyState, BodySymptom, MedicalCondition, HealthBehaviour |

This class list is my first proposal, so keep it in one place where it's easy to change. Later, Feeling aligns with MFOEM and childhood events with ACESO; don't import them now.

**Relations:**
- ledTo (Event → Item)
- causes (Item → Item); a sub-property of the transitive causesIndirectly
- eases (Item → Item), used for resources
- before (Event → Event); transitive, with after as its inverse
- bandBefore (AgeBand → AgeBand); transitive
- inAgeBand, inPeriod (functional)
- ageAtEvent (int)
- Rule outputs: inMutualLoop (symmetric), InLoop (class), relevantToLoop, childhoodRootOf, crossAxisLink

**Value lists** (individuals, declared AllDifferent):
- intensity: mild / moderate / severe
- frequency: rarely / sometimes / often / constantly
- quality: good / fair / poor
- duration: short / normal / long
- polarity: burden / resource / neutral
- AgeBand: band_5_9, band_10_14, band_15_19, band_20_24, band_25_plus. There is no band under 5. 25 and over is one band.
- Period: childhood (<15), adolescence (15–19), adulthood (20+)
- statedBy: participant / practitioner / extraction / reasoner
- EpistemicStatus: ReportedFact > ReasonableInference > ClinicalHypothesis > Uncertain

**Defined classes** (classified by HermiT):
- Resource ≡ Item ⊓ polarity value resource
- HighBurden ≡ Item ⊓ (intensity value severe ⊔ (intensity value moderate ⊓ frequency value often))

**Statements:**
- Every asserted fact (a class membership, ledTo, causes, eases, an attribute value, an age) has a Statement with: subject, predicate, object/value, statedBy, status, source document, session, French quote + English translation, and a date.
- The fact itself is also asserted directly as a triple, because rules and reasoners read the direct triples.
- Pass-2 output = statements with statedBy extraction.
- Validate in Python that each French quote really appears in the source text. Flag a statement that fails this check as unverified; never drop it silently.

**Personal graphs:** one Owlready2 World / SQLite file per participant, importing the shared schema. Snapshot it after each session (initial, s02, s03).

**SHACL** (shared schema, checked with pySHACL on every build):
- every Statement has exactly one statedBy, one status and one source;
- every Item has exactly one axis-module class or more;
- every Event with ageAtEvent has an int value ≥ 0.

## Reasoning (backend/reason.py): follow rules/shared_rules.yaml exactly
1. Assert the direct triples into a fresh World, with no rule that uses built-ins.
2. HermiT: consistency + defined classes.
3. Add all the rules from the YAML, then run Pellet with infer_property_values=True and infer_data_property_values=True.
4. For every triple the reasoner adds, create a Statement with statedBy = reasoner, rule = its id, and derivedFrom = the supporting statements (match the rule body with SPARQL). Its status = the weaker of (weakest supporting status, the rule's status_cap); "inherit" means the weakest supporting status.
5. SPARQL property paths over causes: list maintenance loops of length 2–5 with their members.
6. close_world on Resource: an under-used resource eases at most one item.
7. networkx centrality on the causes graph: the central item.
8. Experimental index (0–100): a transparent formula built from loop items, weighted by HighBurden/intensity and by status (fact 1.0, inference 0.7, hypothesis 0.4, uncertain 0.2), lowered by resources that ease loop items. Document it in the README and show it in the UI. It must move between sessions in line with the P4 update.

Known pitfalls, all found in testing:
- HermiT crashes on SWRL built-ins, so the Pellet rules must not exist in the World when HermiT runs.
- Pellet didn't chain a rule whose body uses a class inferred by another rule; the YAML already inlines those conditions.
- Cross-axis rules use direct `causes` only.
- Owlready2 isn't safe across concurrent requests: use one World per request/participant, plus a lock.

## Sample data (you write it, in French, all fictional)
One fictional adult participant. The case must exercise every rule:
- an event before age 5 (no band; childhood period);
- a childhood event that ledTo items on at least two axes;
- an item caused by a ledTo item, which must NOT inherit the period;
- one causes-loop across the mental and physical axes;
- a childhood-rooted item feeding that loop;
- one resource that eases a loop item, and one under-used resource;
- items with intensity/frequency values, so HighBurden is non-empty.

The files:
- data/participant_01/questionnaire.pdf: the N.I.T.R.A. questionnaire FILLED IN, with the blank form's sections and question headings and detailed French answers. Generate it from a source in data/participant_01/src/.
- data/participant_01/notes_intake.md: the practitioner's intake notes, covering what P1 asks for (key biographical facts, the participant's exact phrases, repetitions, contradictions, body reactions, relational elements, turning points, clinical intuitions).
- data/participant_01/session_02.md: a follow-up session. Pre-computed.
- data/participant_01/session_03.md: added LIVE in the demo. It must visibly change the graph: the loop weakens (an intensity or frequency goes down, or a causes link is withdrawn), a resource gets stronger, and one new item appears.

## PDF ingestion
- Use pdfplumber (or pypdf as a fallback), and map answers to questions using the blank template's headings.
- Tolerate Google Forms headers and footers (date, URL, "Page x sur 15").
- Output: JSON of section → question → answer.

## LLM pipeline (backend/llm/)
- P1: questionnaire JSON + intake notes → text cartography.
- Pass 2 (ours): P1 text + sources → statements (Pydantic schema). Every statement's class, relation and value comes from the schema and value lists, and anything else is rejected and logged. It also gives a statedBy and a status.
- P3: participant version, from the P1 cartography. Show it as "Draft: practitioner review required before sharing".
- Per follow-up session: P5, then P4 with the previous cartography + the new notes, then pass 2. Produce a DIFF: items added / strengthened / weakened / removed, and loops formed / broken.
- Stream the outputs, use generous max_tokens and timeouts, show progress, and cache everything.
- `make precompute`: runs P1, P3 and the s02 update, and warms the cache for s03.

## API (FastAPI)
GET /participants, GET /participants/{id}, GET /participants/{id}/graph?session=…, GET /participants/{id}/cartography?session=…, GET /participants/{id}/participant-version, POST /participants/{id}/sessions (upload .md/.txt → P5 + P4 + pass 2 + reasoning, with streaming progress), GET /participants/{id}/trace?session=…

## Front end: mockup layout, in English, two top-level tabs
1. "Participant":
   - Left column: overview (central-core hypothesis, onset, last session, experimental index gauge labelled experimental) and a timeline of events ordered by `before`, with age bands and periods shown.
   - Centre: the graph. Nodes are coloured BY AXIS (orange social, blue mental, green physical; split colours for multi-axis items) and labelled with the item + its class. Events are neutral grey. Edges are labelled led to / causes / eases. Inferred statements are drawn dashed; hypothesis/uncertain statements are faded. Resources get a ring. Click → drawer with the statements behind the item (quote FR + EN, statedBy, status, rule id if inferred).
   - Under the graph: insight cards (Central item, Critical loop, Under-used resource).
   - Right column: a "Cartography" panel with tabs Expert (P1/P4), Session reading (P5) and Participant version (P3), plus a session selector.
   - Bottom strip: "Recent events impacting the cartography" plus an "Add session" button.
   - After an update, animate the change and show the diff.
2. "How it works" (for the jury): pipeline steps with status, timing and a cached/live badge; the exact prompt sent; the pass-2 statements; SHACL results; HermiT results; the rules fired (id, bindings, resulting status); the SPARQL loop query + rows; the index formula and its value per session; a "next" note (scales, journal, MFOEM/ACESO alignment via ROBOT + SSSOM, P2, assistant).
- The mockup's other nav items are visible but disabled. No crashes on stage.

## Tests (pytest)
- rules/rules_smoke_test.py still gives the expected results listed at the bottom of shared_rules.yaml.
- On participant_01, every rule family fires at least once, and the item caused by a ledTo item has no period.
- Inferred statements get the right status (inherit vs cap) and derivedFrom links.
- SHACL passes; a broken statement (no statedBy) fails it.
- The PDF parser recovers every question; quote verification flags a fake quote.
- After session_03: the loop is weaker, the resource stronger, and the index moves in the expected direction.
- With the API key unset, everything works from the cache.

## Deliverables
- README.md: update the existing one with setup on my OS, the run commands, offline rehearsal, the index formula and the privacy note (fictional data only; real data = GDPR art. 9 health data → consent, HDS hosting in France, a policy before any LLM API use).
- TALK_TRACK.md: English, solo, about 5 minutes, mapped to clicks. Flow: problem + inputs → one input registered across three axes (show the separation chain) → the participant's graph + insights → live "Add session" → diff → "How it works": statements, rules, statuses → next. Add 5 jury questions with short answers: why an ontology and not just the LLM text; why Owlready2 (and the Java/Pellet pin); hallucination control (verbatim prompts, quote verification, statedBy + status, status caps on rules, practitioner review); privacy/GDPR; what the index means and its limits.

## Done means
- `make precompute`, then the one command, runs the full demo in the browser.
- `pytest` passes, and it works both live and from the cache.
- Show me screenshots of both tabs before and after session_03, next to the mockup, and list anything you couldn't match.

Work in small steps, and run things as you go. Decide routine choices yourself and note them in the README. Ask me only if the host's materials or rules/shared_rules.yaml contradict this brief.
