# Talk track: about 5 minutes, solo, in English

**Before you start**
- Run `make dev`, open http://localhost:5173, full screen.
- If session 3 is already there, press **Reset for rehearsal**.
- Keep the folder `data/participant_01` open in the file picker.
- Read the index numbers from your screen. They depend on the saved answers.
- If the badge says "sample", say so: those texts were written by hand for testing.

---

### 1. The problem (0:00 to 0:40)
**Screen:** Participant tab, session 2.

> "Omega Human helps a practitioner turn a questionnaire and session notes into a map of a case. Today a language model writes that map as long text. Text is hard to check, hard to compare over time, and you cannot ask it questions.
> My project is the layer underneath: a shared schema, and one personal graph per participant that can be checked and reasoned over.
> Everything you see is fictional, and nothing here is a diagnosis."

### 2. One input, three axes (0:40 to 1:40)
**Click:** the grey ball "Parents' separation". Read the first statements in the drawer.

> "The inputs are a 44-question questionnaire, as a PDF, and the practitioner's notes, both in French. Here is one event: the parents' separation, at age seven.
> It led to a family change. Orange: social. It also led to a fear of abandonment. Blue: mental. That fear causes anxiety, and anxiety causes poor sleep. Green: physical.
> One input, three axes. And each link is a statement: who said it, how sure we are, and the French quote, which Python found in the source."

**Point at** the age band and period in the drawer.

> "The participant gave an age. The rules worked out the age band and the period, and passed them on to what the event led to. Anxiety has no period, because the event did not lead to it directly."

### 3. What the ontology finds (1:40 to 2:25)
**Click:** Show it, on "Critical loop detected". Then Show everything.

> "These cards are computed, not written by the language model. The central item comes from graph centrality. The loop comes from a SPARQL query. The under-used resource comes from closed-world reasoning: a resource that eases at most one thing. Dashed lines were inferred by the rules."

### 4. A new session, live (2:25 to 3:25)
**Click:** Add session. Choose `session_03.md`.

> "Now a follow-up session arrives. The host's prompts read it and update the map. My pass lists only what changed, then the reasoners run again."

**When "What changed" appears:**

> "The loop is weaker: the sleep problem and the checking are less frequent. The choir is used more, and it now sits on two axes, so its ball is split in two colours. And something new has appeared. The experimental index moves from [first number] to [second number]. It is not a clinical measure: it only summarises the graph."

### 5. How it works (3:25 to 4:30)
**Click:** How it works. **Open** rule LO4.

> "Every step is visible, with its time and whether the answer is live, cached or a sample. SHACL checks the shape of the data. HermiT checks for contradictions. Then Pellet applies 22 shared rules, read from one file.
> Look at this rule: childhood root of a loop. Its result can never be more than a clinical hypothesis, even if every input is a reported fact. And it lists the statements it came from."

### 6. What is next (4:30 to 5:00)

> "Next: scales and the participant's journal as new sources, aligning feelings with MFOEM and childhood events with ACESO, and a review of the rules with the host's clinicians. Thank you."

---

## If something goes wrong

| Problem | Do this |
|---|---|
| 3D does not show | Click **2D** |
| The graph looks crowded | Click **Inferred** in the legend to hide the dashed lines |
| Claude cannot be reached | Nothing: saved answers are used |
| Wrong file chosen | Press **Close** and choose again |
| Page frozen | Reload. Session 3 is kept once it has finished. |

## Likely questions

**Why an ontology and not just the language model's text?**
Text cannot be checked by a program. With an ontology, contradictions are detected, loops are found by a query, and two sessions can be compared exactly. The same graph always gives the same reasoning.

**Why Owlready2, and why that version?**
It puts OWL classes directly in Python, runs HermiT and Pellet, and supports SWRL and SPARQL. I pin version 0.49 because newer ones include a Pellet that needs Java 25. The limit is its SPARQL engine: some queries fail, so I match rule bodies with rdflib, and a test checks that two loop searches agree.

**How do you control hallucinations?**
Six ways. The host's prompts are sent word for word. Only words from the schema are accepted; the rest is rejected and logged. Every quote is checked against its source. Every statement says who stated it and how sure we are. Inferred statements have status caps. And a practitioner must review before anything is shared. A quote check proves the words exist. It does not prove the interpretation is right, so the review matters.

**How do you decide the status of an inferred statement?**
It is the weaker of two things: the weakest statement it was derived from, and the cap of the rule. For example, a cross-axis link between two reported facts is still only a hypothesis, because the rule's cap says so. A rule marked "inherit" has no cap: an age band is as certain as the age. So reasoning can never make something look more certain than its sources. If a quote could not be found, it counts as uncertain.

**What about privacy and GDPR?**
This demo has no real data. Real answers would be health data under article 9: explicit consent, HDS-certified hosting in France, and a reviewed policy for any LLM API.

**What does the index mean, and what are its limits?**
It compares how heavy the items in loops are with how much the resources relieve them. It goes down when a loop weakens or a resource is used more. The weights are my choice, it depends on what was extracted, and it has not been validated. It can show a direction inside one case. It cannot compare two people.
