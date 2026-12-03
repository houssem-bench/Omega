"""Build what is sent to Claude. The host's prompts are used word for word."""
from __future__ import annotations

import json

from backend import config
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


RULES = """Rules
- Use only what is in the documents. Never invent. Never give or imply a diagnosis.
- quote_fr: copy a short passage (4 to 20 words) character for character from ONE source document,
  in French. Do not join two passages, shorten with dots, or fix spelling. A program checks every quote.
- Quote the source documents, never the cartography (it is an interpretation, not evidence).
- quote_en: a faithful English translation of quote_fr. source: the id of the document quoted.
- id: short lowercase English with underscores. label: 1 to 4 English words.
- status: ReportedFact (said or observed), ReasonableInference, ClinicalHypothesis, Uncertain.
  Follow the cartography's own wording. A link is often less certain than its two ends.
- levels: one or more of Archaic, Affective, Symbolic, Cognitive, Identity. A symptom felt in the
  body, or about basic safety, includes Archaic.
- strength: 1 weak, 2 moderate, 3 strong, as it stands now.
- date: for LifeEvent, as given ("1994", "2026-02"); otherwise an empty string.
- Relations: A maintains B = A keeps B going. A triggers B = A sets B off. A protectsAgainst B =
  A shields from B. R supports X = resource R helps the person with X (R must be a Resource).
  linkedTo = related, direction unknown. Both ends of a link must be existing node ids.
- Follow the maintenance loops the text describes, step by step, and close each loop only if
  the documents support every step.
"""


def pass2_initial(cartography: str, sources: dict[str, str]) -> str:
    docs = "\n\n".join(f'<document id="{k}">\n{v}\n</document>' for k, v in sources.items())
    return f"""Turn a clinical cartography into a graph of nodes and links.

{RULES}
- Return 16 to 24 nodes covering Symptom, Emotion, Cognition, Behaviour, Context and Resource, plus
  3 to 6 LifeEvent nodes. Include resources the person has stopped using.
- central_core: one or two sentences that condense section II of the cartography.
- symptom_onset: a few words on when the current symptoms began.

Source documents
{docs}

<cartography>
{cartography}
</cartography>
"""


def pass2_update(graph: dict, session: str, reading: str, cartography: str, notes: str) -> str:
    slim = {
        "nodes": [{k: n[k] for k in ("id", "category", "label", "strength", "status")} for n in graph["nodes"]],
        "links": [{k: l[k] for k in ("source_id", "relation", "target_id", "strength", "status")} for l in graph["links"]],
    }
    return f"""A follow-up session took place. List only what changed in the graph.

{RULES}
- Quotes must come from the document "{session}", and source must be "{session}".
- Reuse existing ids. Add a node only for something new. Change only what the session supports.
- strengthened or weakened means the number moves: give the new strength. Use "removed" only when
  the session shows the thing is gone; a first improvement is "weakened".
- Weakening a loop means lowering the links that form it. A resource that helps more means raising
  its supports links or adding new ones.
- added_links may join new or existing nodes. central_core: updated, one or two sentences.

Current graph
{json.dumps(slim, ensure_ascii=False)}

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


def schema_of(model) -> dict:
    return model.model_json_schema()


EXTRACTION_SCHEMA = schema_of(Extraction)
UPDATE_SCHEMA = schema_of(Update)
