# Open Project 1984 in Protégé or WebProtégé

Fictional data only. Regenerate with `python scripts/export_protege.py [session]` (default: latest session).

| File | What it holds | Open with |
|---|---|---|
| `project1984_session_03_asserted.owl` | Shared schema · shared SWRL rules · what was extracted for participant_01 (entities, direct triples, statements with quotes, statedBy, status) | **Protégé + Pellet**: `Reasoner > Pellet > Start reasoner` (about 3 s). HermiT cannot run the rules (SWRL built-ins). |
| `project1984_session_03_inferred.owl` | Everything above **plus** every conclusion of HermiT, Pellet and the rules (each one a Statement stated by the reasoner, with its rule id and derivedFrom) **plus** the BFO alignment (BFO 2020, IAO, MF, MFOEM, OGMS modules and the bridge) | **WebProtégé** or Protégé **without** starting a reasoner (Pellet with BFO + MFOEM takes minutes) |

## What to look at

- **Classes:** `Item` → `MentalItem` → `Feeling`. In the inferred file, `Feeling` also sits under MFOEM *subjective affective feeling*, then BFO *process*: that is the BFO alignment.
- **Individuals:** `fear_of_abandonment`, `anxiety`, `poor_sleep`, `parents_separation`… Click one to see its types and links (`ledTo`, `causes`, `eases`, `inAgeBand`, `inPeriod`, `inMutualLoop`).
- **Statements:** individuals of class `Statement` (`st_…` extracted from the sources, `in_…` inferred by the reasoner). Each has `statementSubject`, `statementPredicate`, `statementObject`, `statedBy`, `hasStatus`, `quoteFr`, `quoteEn`, `ruleId`, `derivedFrom`.
- **Rules:** Protégé `Window > Tabs > SWRLTab`.

In the asserted file after Pellet, inferred values appear in yellow (Protégé): age bands and periods, mutual loops (checking ↔ poor sleep, checking ↔ shame), childhood roots (fear of abandonment → anxiety), resources relevant to a loop (choir → poor sleep).
