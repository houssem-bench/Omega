# Design: Knowledge and Documents sections

17 December 2026. Status: approach approved in discussion; this document awaits review.

## Intent

Two of the sections in Aude's mockup, built on the existing demo as part of the graded prototype.

- **Documents (Documents)**: the practitioner reads what a fact came from and decides whether it is right.
- **Knowledge (Connaissances)**: a browser for the shared ontology, so anyone can see what the system is able to say.

## Goals

- List the participant's documents and show each one's text with the quoted passages highlighted.
- Accept, reject (with a reason) or correct each statement taken from a document.
- A rejection or correction changes the graph, the insights and the index, without calling Claude.
- Decisions survive `make precompute` and a restart.
- Browse classes by axis, relations, value lists and the 22 rules in plain English.

## Not doing

- Editing the ontology from the page. Knowledge is read-only.
- A library of clinical articles.
- Uploading new kinds of documents. Session notes are still added with "Add session".
- Rewriting the P1/P4 text cartography after a review.
- Alerts and Monitoring (another team member).

## Must never happen

- Accepting a statement raises its status. Accept only records that someone checked it.
- A review changes a host prompt or its cache key, which would break the offline demo.
- A statement is deleted. Rejected and replaced ones stay, marked, with the reason.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. Overlay (chosen).** Keep the saved graph as Claude produced it. Apply decisions on top when it is served, then reason again. | The LLM step, cache and offline demo are untouched. The next session's P4 does not learn of a rejection; its result is corrected by the same overlay. |
| B. Rewrite the saved snapshot. | Simple to read, but session 2 is built from the initial graph, so one decision means rebuilding the chain and asking Claude again. |
| C. A database of statements. | The right long-term home, but it is a larger change to a part all three of us depend on. |

## How it works

- A decision is keyed by the statement's content (session, source, subject, predicate, object, quote), not its number, so it still matches after a rebuild.
- Decisions are stored in `reviews/<participant>.json`.
- A rejected statement is marked not in use. The existing reasoning then ignores it.
- A correction rejects the original and adds a new statement stated by the practitioner, with the same quote.
- Sections are listed in one frontend registry. Each team member adds one line.

## Left to the builder

Layout inside Aude's visual style, endpoint names, wording.

## Known limits

- One participant.
- External alignments shown are only those in the merged ontology today (Feeling to MFOEM, plus one unvalidated candidate). ACESO is not integrated.
- No login, so a decision is not attributed to a named practitioner.
