"""Build what is sent to Claude. The host's prompts are used word for word."""
from __future__ import annotations

import json

from backend import config
from backend.onto import shared
from backend.onto import statements as st
from backend.onto.shared.values import VALUES
from backend.schema import Extraction, Update

ENGLISH = "Rédige l'intégralité de ta réponse en anglais."
P1_SLOT_START = "[TOUT LE MATÉRIAU CLINIQUE"


def host(name: str) -> str:
    return (config.PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()


def _fill(text: str, slot: str, values: list[str]) -> str:
    """Replace each placeholder in order, and refuse to guess if the count is off."""
    parts = text.split(slot)
    if len(parts) != len(values) + 1:
        raise ValueError(f"Expected {len(values)} x {slot}, found {len(parts) - 1}")
    out = parts[0]
    for value, rest in zip(values, parts[1:]):
        out += value + rest
    return out


def p1(questionnaire: str, notes: str) -> str:
    text = host("p1_initial")
    at = text.index(P1_SLOT_START)  # the placeholder runs to the end of the prompt
    material = f"# Questionnaire\n\n{questionnaire}\n\n# Notes du praticien\n\n{notes}"
    return f"{text[:at]}{material}\n\n{ENGLISH}"


def p2(cartography: str) -> str:
    # Like P3: no placeholder, so the map it refers to comes first.
    return f"<cartographie>\n{cartography}\n</cartographie>\n\n{host('p2_points')}\n\n{ENGLISH}"


def p3(cartography: str) -> str:
    # P3 has no placeholder, so the map it refers to comes first.
    return f"<cartographie>\n{cartography}\n</cartographie>\n\n{host('p3_participant')}\n\n{ENGLISH}"


def p4(previous: str, notes: str) -> str:
    text = _fill(host("p4_update"), "[ICI LA CARTOGRAPHIE ANTÉRIEURE]", [previous])
    text = _fill(text, "[ICI LES NOUVELLES DONNÉES]", [notes])
    text = _fill(text, "[ICI SI BESOIN]", ["Voir les notes ci-dessus.", "Aucun élément fourni."])
    return f"{text}\n\n{ENGLISH}"


def p5(reference: str, notes: str) -> str:
    text = _fill(host("p5_session"), "[ICI]", [reference, notes, "Voir les notes ci-dessus."])
    return f"{text}\n\n{ENGLISH}"


# Change this whenever the pass 2 prompt or its JSON shape changes: it is part of the cache key.
PASS2_VERSION = "pass2-v2.0"


def vocabulary() -> str:
    lines = ["Classes (predicate: type). Use exactly these names:", "- Event: something that happened at a moment in life"]
    for m in shared.AXES:
        lines += [f"- {m.NAME} axis: " + "; ".join(f"{c} ({text})" for c, text in m.CLASSES.items())]
    lines += ["An item may have classes on two axes, as two separate type statements.", "", "Values:"]
    lines += [f"- {p}: {', '.join(v)}" for p, v in VALUES.items()]
    return "\n".join(lines)


RULES = f"""Rules
- Use only what is in the documents. Never invent. Never give or imply a diagnosis.
- One statement = one fact: subject, predicate, object. Split a sentence into several statements.
- Every entity used needs at least one type statement. Never use Event together with an item class.

{vocabulary()}

Relations:
- ledTo: from an Event to an Item that STARTED because of it. At most one ledTo per item: its start.
  If an event only made an existing item worse, do not use ledTo.
- causes: from an Item to another Item. Use it whenever one item feeds or keeps up another.
  Never use causes with an Event.
- eases: from a resource (an item with polarity resource) to an Item that it relieves.
- Follow the maintenance loops the text describes step by step, and close a loop only if the
  documents support every step.

Ages: for every event give ageAtEvent as a whole number when it is stated or can be worked out from
the date of birth (then status ReasonableInference, statedBy extraction). Otherwise leave it out.

statedBy: participant = their own words or questionnaire answer say this fact; practitioner = the notes
say it; extraction = you worked it out.
status: ReportedFact (said or observed), ReasonableInference, ClinicalHypothesis, Uncertain. Follow the
cartography's own wording. A causal link is often less certain than its two ends.

Quotes:
- quote_fr: a short passage (3 to 20 words) copied character for character from ONE source document, in
  French. Do not join two passages, shorten with dots, or fix spelling. A program checks every quote.
- Quote the source documents, never the cartography: it is an interpretation, not evidence.
- quote_en: a faithful English translation. source: the id of the document quoted.

Entities: id = short lowercase English with underscores; label = 1 to 4 English words.
"""


def pass2_initial(cartography: str, sources: dict[str, str]) -> str:
    docs = "\n\n".join(f'<document id="{k}">\n{v}\n</document>' for k, v in sources.items())
    return f"""Turn a clinical cartography into statements for an ontology.

{RULES}
- Return 16 to 26 items over the three axes and 3 to 7 events. Give polarity to every item, and
  intensity or frequency when the documents support it. Include resources no longer used.
- central_core: one or two sentences that condense section II of the cartography.
- symptom_onset: a few words on when the current difficulties began.

Source documents
{docs}

<cartography>
{cartography}
</cartography>
"""


def pass2_update(graph: dict, session: str, reading: str, cartography: str, notes: str) -> str:
    now = {"entities": {e: v["label"] for e, v in graph["entities"].items()},
           "facts": [" ".join(k) for k in sorted(st.facts(graph))]}
    return f"""A follow-up session took place. List only what is new or has changed.

{RULES}
- Quotes must come from the document "{session}", and source must be "{session}".
- Reuse existing ids. Add an entity only for something new.
- To change a value (for example a frequency going down), state the new value: it replaces the old one.
  A first improvement lowers intensity or frequency; it does not remove the item.
- A resource that helps more: state its new frequency and any new eases statement.
- withdrawals: only facts that the session shows are no longer true, written exactly as in the list.
- central_core: updated, one or two sentences.

Current graph
{json.dumps(now, ensure_ascii=False)}

<document id="{session}">
{notes}
</document>

<session_reading>
{reading}
</session_reading>

<updated_cartography>
{cartography}
</updated_cartography>
"""


EXTRACTION_SCHEMA = Extraction.model_json_schema()
UPDATE_SCHEMA = Update.model_json_schema()
