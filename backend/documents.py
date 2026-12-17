"""The participant's documents, with the quoted passages marked."""
from __future__ import annotations

import unicodedata

from backend import review
from backend.onto import statements as st
from backend.onto.shared import CLASSES, RELATIONS
from backend.onto.shared.values import VALUES

NAMES = {"questionnaire": "Questionnaire", "notes_intake": "Intake notes",
         "session_02": "Session 2 notes", "session_03": "Session 3 notes"}
RISK = ["Uncertain", "ClinicalHypothesis", "ReasonableInference", "ReportedFact"]  # least certain first


def _flat(text: str) -> tuple[str, list[int]]:
    """The text as quotes are compared, plus where each kept character came from."""
    out, at, space = [], [], True
    for i, c in enumerate(text):
        if c.isspace() or c in '«»"“”*':
            if not space:
                out.append(" ")
                at.append(i)
                space = True
            continue
        for low in ("'" if c == "’" else c.lower()):
            out.append(low)
            at.append(i)
        space = False
    return "".join(out), at


def segments(text: str, quotes: dict[str, str]) -> list[dict]:
    """The whole text cut into pieces, each with the ids of the quotes covering it."""
    text = unicodedata.normalize("NFC", text)
    flat, at = _flat(text)
    spans = {}
    for sid, quote in quotes.items():
        q = st.normalise(quote)
        start = flat.find(q) if len(q) >= 4 else -1
        if start >= 0:
            spans[sid] = (at[start], at[start + len(q) - 1] + 1)
    cuts = sorted({0, len(text), *(x for span in spans.values() for x in span)})
    return [{"text": text[a:b], "ids": [sid for sid, (s, e) in spans.items() if s <= a and b <= e]}
            for a, b in zip(cuts, cuts[1:])]


def _mine(snap: dict, doc: str) -> list[dict]:
    graph = review.apply(snap["graph"], {}) if "key" not in (snap["graph"]["statements"] or [{}])[0] else snap["graph"]
    return [s for s in graph["statements"] if s["source"] == doc and review.reviewable(s)]


def listing(snap: dict) -> list[dict]:
    out = []
    for doc in snap["sources"]:
        mine = [s for s in _mine(snap, doc) if not s.get("replaces") and s["review"] != "add"]  # only what was extracted
        out.append({"id": doc, "name": NAMES.get(doc, doc), "statements": len(mine),
                    "reviewed": sum(bool(s["review"]) for s in mine), "unverified": sum(not s["verified"] for s in mine)})
    return out


def _options(graph: dict, s: dict) -> list[dict]:
    """What the object of this statement could be corrected to."""
    p = s["predicate"]
    if p == "type":
        ids = ["Event"] if s["object"] == "Event" else list(CLASSES)
    elif p in VALUES:
        ids = VALUES[p]
    elif p in RELATIONS:
        ids = [e for e in graph["entities"] if st.kind(graph, e) == RELATIONS[p][1] and e != s["subject"]]
    else:
        return []
    return [{"id": i, "label": graph["entities"].get(i, {}).get("label", i)} for i in ids]


def detail(snap: dict, doc: str) -> dict:
    graph = snap["graph"]
    mine = sorted(_mine(snap, doc), key=lambda s: -1 if s["verified"] is False
                  else RISK.index(s["status"]) if s["status"] in RISK else len(RISK))
    parts = segments(snap["sources"][doc], {s["id"]: s["quote_fr"] for s in mine})
    shown = {i for p in parts for i in p["ids"]}
    label = lambda e: graph["entities"].get(e, {}).get("label", e)
    return {"id": doc, "name": NAMES.get(doc, doc), "segments": parts,
            "entities": sorted(({"id": e, "label": label(e), "kind": st.kind(graph, e)} for e in graph["entities"]
                                if st.kind(graph, e)), key=lambda e: e["label"]),
            "predicates": [{"id": p, "subject": a, "target": b, "values": []} for p, (a, b) in RELATIONS.items()]
                          + [{"id": p, "subject": "Item", "target": None, "values": v} for p, v in VALUES.items()],
            "statements": [{**s, "subject_label": label(s["subject"]), "object_label": label(s["object"]),
                            "options": _options(graph, s)} for s in mine],
            "warning": snap.get("warning", ""),
            "unlocated": [s["id"] for s in mine if s["id"] not in shown]}
