# Talk track: about 5 minutes, solo, in English

**Before you start**
- Run `make dev`, open http://localhost:5173, full screen.
- If session 3 is already there, press **Reset for rehearsal**.
- Keep the folder `data/participant_01` open in the file picker.
- Read the index numbers from your screen. They depend on the saved answers.
- If the badge says "sample", say so: those texts were written by hand for testing.

---

### 1. The problem (0:00 to 0:45)
**Screen:** Participant tab, session 2.

> "Omega Human helps a practitioner turn a questionnaire and session notes into a map of a case. Today a language model writes that map as long text. Text is hard to check, hard to compare over time, and you cannot ask it questions.
> My project is the layer underneath: an ontology that stores the map as a graph, checks it and reasons over it.
> Everything you see is fictional, and nothing here is a diagnosis."

### 2. From documents to graph (0:45 to 1:45)
**Click:** Initial. **Click** a purple node, for example the sleep symptom.

> "The inputs are a 44-question questionnaire, as a PDF, and intake notes, both in French. The host's prompt is sent word for word and gives the text on the right. A second pass, which is mine, turns that text into nodes and links.
> Each node keeps its evidence: the French quote, a translation, the source and how certain it is. Python checks that the quote really appears in the source. If it does not, the node is marked unverified."

### 3. What the ontology finds (1:45 to 2:30)
**Click:** Session 2. **Click:** Show it, on "Critical loop detected". Then Show everything.

> "These cards are computed, not written by the language model. The central node comes from graph centrality. The loop comes from a SPARQL query. The under-used resource comes from closed-world reasoning: a resource that supports at most one thing."

### 4. A new session, live (2:30 to 3:30)
**Click:** Add session. Choose `session_03.md`.

> "Now a follow-up session arrives. The host's prompts read it and update the map. My pass lists only what changed, then the reasoners run again."

**When "What changed" appears:**

> "One loop is weaker. One resource is stronger. Something new has appeared. The experimental index moves from [first number] to [second number]. It is not a clinical measure: it only summarises the graph."

### 5. How it works (3:30 to 4:30)
**Click:** How it works.

> "Every step is visible, with its time and whether the answer is live, cached or a sample. HermiT checks for contradictions. Pellet applies the rules. Here are the rules, what they found, the loop query and the index formula. Here is the exact prompt that was sent."

**Click** one prompt to open it, then close it.

### 6. What is next (4:30 to 5:00)

> "Next: a ROBOT and SSSOM build pipeline, linking Emotion to MFOEM and childhood events to ACESO, and SHACL checks. Then a review with practitioners. Thank you."

---

## If something goes wrong

| Problem | Do this |
|---|---|
| 3D does not show | Click **2D** |
| Claude cannot be reached | Nothing: saved answers are used |
| Wrong file chosen | Press **Close** and choose again |
| Page frozen | Reload. Session 3 is kept once it has finished. |

## Likely questions

**Why an ontology and not just the language model's text?**
Text cannot be checked by a program. With an ontology, contradictions are detected, loops are found by a query, and two sessions can be compared exactly. The reasoning gives the same result each time for the same graph.

**Why Owlready2?**
It puts OWL classes directly in Python, runs HermiT and Pellet, supports SWRL and SPARQL, and stores everything in one place. The limit is its SPARQL engine: some path queries fail, so I used two searches and a test checks that they agree.

**How do you control hallucinations?**
Four ways. The host's prompts are sent word for word. Every quote is checked against its source. Every node and link says how certain it is. And a practitioner must review before anything is shared. A quote check proves the words exist. It does not prove the interpretation is right, so the review matters.

**What about privacy and GDPR?**
This demo has no real data. Real answers would be health data under article 9: explicit consent, HDS-certified hosting in France, and a reviewed policy for any LLM API.

**What does the index mean, and what are its limits?**
It compares the weight of the links inside loops with the weight of the support links. It goes down when loops weaken or support grows. The weights are my choice, it depends on what was extracted, and it has not been validated. It can show a direction inside one case. It cannot compare two people.
