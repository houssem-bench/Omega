# Project 1984: an ontology under Omega Human's clinical cartography

A questionnaire and session notes (in French) become a clinical map (in English). The map is stored as a graph in an Owlready2 ontology. The ontology finds maintenance loops, under-used resources and the most central node, and shows how the case changes from one session to the next.

**Fictional data only. No diagnosis is ever produced. The index is experimental and is not a clinical measure.**

## Set up (Windows 11)

You need Python 3.11+, Node 20+, Java 8 or newer, and `make`. Run these in PowerShell, in this folder:

```
make setup
copy .env.example .env
make precompute
make dev
```

Skip the `copy` line if `.env` already exists. Then open http://localhost:5173. Press Ctrl+C to stop.

| Command | What it does |
|---|---|
| `make setup` | Installs the Python and web libraries |
| `make precompute` | Prepares the initial map and session 2, and saves the answers needed for session 3 |
| `make dev` | Starts the server (port 8000) and the page (port 5173) |
| `make test` | Runs the automatic tests (about 2 minutes) |
| `make samples` | Rewrites the hand-made sample answers |

## The `.env` file

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | Your Claude key. Leave empty to work offline. |
| `LLM_MODEL` | Claude model. Default: `claude-opus-5-5` |
| `LLM_MODE` | `cache_first`: use a saved answer if there is one. `live_first`: ask Claude, and use a saved answer only if that fails. |
| `LLM_MAX_TOKENS`, `LLM_TIMEOUT_SECONDS` | Limits for one call |
| `BACKEND_PORT`, `FRONTEND_PORT` | 8000 and 5173 |
| `JAVA_EXE` | Path to Java, only if it is not found by itself |

Never share or commit `.env`. It is listed in `.gitignore`.

## Where an answer comes from

| Badge | Meaning |
|---|---|
| **live** | Claude answered just now |
| **cached** | Claude answered earlier and the answer was saved |
| **sample** | Written by hand for testing. **Not from Claude.** |

Samples are only used when there is no real saved answer and Claude cannot be reached. With a key set, samples are skipped and Claude is called.

Saved answers are found by a hash of the model, the full prompt (which contains the inputs) and the JSON shape. Changing a prompt, a participant file or the model means running `make precompute` again.

## Rehearse offline

1. Once, with a key: `make precompute`
2. Turn off the internet, then `make dev`
3. Press **Add session** and choose `data/participant_01/session_03.md`
4. Press **Reset for rehearsal** to start over

To replay the whole demo in a browser and take screenshots, start the app, then run `python scripts/rehearse.py` (needs Playwright and Chrome).

## How it works

1. **PDF parse.** pdfplumber reads the questionnaire (pypdf is the backup). The blank form's headings are used to match 44 questions to 44 answers.
2. **Host prompts.** P1, P3, P4 and P5 are sent in French, word for word, plus one line asking for English. `scripts/extract_prompts.py` checks them against the Word file.
3. **Pass 2 (ours).** A second prompt turns the text into JSON nodes and links. Pydantic refuses any extra or missing field.
4. **Quote check.** Python looks for every French quote in its source document. A quote that is not found is marked "unverified". It is never dropped.
5. **Ontology.** Owlready2 builds a separate world for each session, so versions cannot mix.
6. **HermiT** checks for contradictions and classifies. Example: `SomaticSymptom = Symptom and atLevel value Archaic`.
7. **Pellet + SWRL** apply the three rules. No rule uses a built-in, and they are added only after HermiT has run.
8. **SPARQL** finds loops of 2 to 5 steps over `maintains` and `triggers`.
9. **close_world** on resources finds those that support at most one node.
10. **networkx** finds the most central node: the average of degree and betweenness.

## The experimental index

```
weight  = link strength (1 to 3) x certainty
load    = total weight of the links that sit on at least one loop
support = total weight of the supports and protectsAgainst links
index   = 100 x load / (load + support + 4)
```

Certainty: reported fact 1.0, reasonable inference 0.7, clinical hypothesis 0.4, uncertain 0.2.

A link is counted once even if it sits on several loops. The constant 4 keeps a very small graph from scoring 100. The weights and the constant are design choices. They have not been validated on participants.

## Choices made while building

- **Owlready2 stays at 0.49.** Versions 0.50 and 0.51 include a Pellet built for Java 25.
- **Vite 6**, because this computer has Node 20.16.
- **Two loop searches.** One query uses a property path to find which nodes are on a loop. Fixed-length queries list each loop. Other ways of writing the path query failed or gave wrong results in Owlready2 0.49. A test checks that the two agree.
- **Changes between sessions are computed from the two graphs**, not taken from Claude.
- **The ball in the middle of the graph is the participant.** It is a drawing only and is not in the ontology.
- **Life events are hidden in the graph at first.** Click "Life events" in the legend to show them.
- **The questionnaire has 4 numbered sections.** "Emotional state" is part of section 2. The real form was followed.
- **Left out of the filled PDF:** the host's real email, form link and author name.
- **P3 is written once**, from the initial cartography.

## Known limits

- The demo has one participant and at most three sessions.
- With `live_first`, adding a session asks Claude three long questions, which is slow for a 5-minute talk. `cache_first` is the default.
- Claude's nodes and wording will differ from the samples, so the index values will differ too.

## Data privacy

Everything here is fictional. Real participant answers would be health data under GDPR article 9. They would need explicit consent, hosting in France with HDS certification, and a reviewed policy before anything is sent to an LLM API. This is out of scope for the demo.

## Folders

| Folder | Content |
|---|---|
| `backend/` | Server, PDF reader, Claude calls, ontology |
| `frontend/` | Web page |
| `prompts/` | The host's five prompts, word for word |
| `data/participant_01/` | The fictional participant |
| `cache/` | Saved answers |
| `runtime/` | Files written by the running app (safe to delete, then `make precompute`) |
| `tests/` | Automatic tests |
| `docs/screenshots/` | Screenshots and comparison with the mockup |
