"""The personal graph as statements: accept, reject with a reason, update, compare.

A statement is never deleted. If its fact stops being used (new value, withdrawn,
conflicting start), it stays in the list with inUse = False and a note saying why.
"""
from __future__ import annotations

import copy
import re
import unicodedata

from pydantic import ValidationError

from backend.onto.shared import AXIS_OF, RELATIONS
from backend.onto.shared.values import VALUES, band_of, period_of, stronger
from backend.schema import TYPES, EntityX, StatementX, WithdrawalX

SESSIONS = ["initial", "session_02", "session_03"]
CONFLICT = "Not used: conflicting start (an earlier event already led to this item)"


# --- Quotes ------------------------------------------------------------
def normalise(text: str) -> str:
    """Ignore case, quote marks and spacing when comparing."""
    text = unicodedata.normalize("NFC", text).replace("’", "'")
    text = re.sub(r"[«»\"“”*]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_found(quote: str, source_text: str) -> bool:
    q = normalise(quote)
    return len(q) >= 4 and q in normalise(source_text)


# --- Reading the graph --------------------------------------------------
def used(state: dict) -> list[dict]:
    return [s for s in state["statements"] if s["inUse"]]


def facts(state: dict) -> dict[tuple, dict]:
    """Each fact in use, with the strongest statement that supports it.

    A statement whose quote was not found keeps its own status on screen, but counts
    as Uncertain here, so an invented quote can never strengthen a conclusion.
    """
    out: dict[tuple, dict] = {}
    for s in used(state):
        if not s["verified"]:
            s = {**s, "status": "Uncertain"}
        k = (s["subject"], s["predicate"], s["object"])
        if k not in out or stronger(s["status"], out[k]["status"]):
            out[k] = s
    return out


def types(state: dict, eid: str) -> list[str]:
    return sorted({s["object"] for s in used(state) if s["subject"] == eid and s["predicate"] == "type"})


def kind(state: dict, eid: str) -> str | None:
    t = types(state, eid)
    return None if not t else "Event" if "Event" in t else "Item"


def axes(state: dict, eid: str) -> list[str]:
    return sorted({AXIS_OF[t] for t in types(state, eid) if t in AXIS_OF})


def value(state: dict, eid: str, predicate: str) -> str | None:
    return next((s["object"] for s in used(state) if s["subject"] == eid and s["predicate"] == predicate), None)


def items(state: dict) -> list[str]:
    return [e for e in state["entities"] if kind(state, e) == "Item"]


def events(state: dict) -> list[str]:
    return [e for e in state["entities"] if kind(state, e) == "Event"]


# --- Writing to the graph ------------------------------------------------
def _reject(state: dict, raw, reason: str) -> None:
    state["rejected"].append({"raw": raw, "reason": reason})


def _parse(state: dict, raw, shape):
    try:
        return shape.model_validate(raw)
    except ValidationError as e:
        first = e.errors()[0]
        _reject(state, raw, f"{'.'.join(map(str, first['loc'])) or 'entry'}: {first['msg']}")
        return None


def _problem(state: dict, x: StatementX) -> str | None:
    """Why this statement does not fit the schema, or None if it does."""
    if x.subject not in state["entities"]:
        return f"unknown entity '{x.subject}'"
    if x.predicate == "type":
        if x.object not in TYPES:
            return f"'{x.object}' is not a class of the schema"
        old = kind(state, x.subject)
        new = "Event" if x.object == "Event" else "Item"
        return f"already an {old}, cannot also be an {new}" if old and old != new else None
    if kind(state, x.subject) is None:
        return f"'{x.subject}' has no accepted class"
    if x.predicate in RELATIONS:
        if x.object not in state["entities"]:
            return f"unknown entity '{x.object}'"
        if x.object == x.subject:
            return "points at itself"
        want = RELATIONS[x.predicate]
        got = (kind(state, x.subject), kind(state, x.object))
        return None if got == want else f"{x.predicate} goes from {want[0]} to {want[1]}, not {got[0]} to {got[1]}"
    if x.predicate == "ageAtEvent":
        if kind(state, x.subject) != "Event":
            return "only events have an age"
        return None if re.fullmatch(r"\d{1,3}", x.object) and int(x.object) <= 120 else f"'{x.object}' is not an age"
    if kind(state, x.subject) != "Item":
        return f"only items have {x.predicate}"
    return None if x.object in VALUES[x.predicate] else f"'{x.object}' is not a value of {x.predicate}"


def _record(state: dict, x: StatementX, session: str, sources: dict, date: str) -> dict:
    s = {"id": f"st_{len(state['statements']) + 1:03d}",
         **x.model_dump(include={"subject", "predicate", "object", "statedBy", "status", "source", "quote_fr", "quote_en"}),
         "session": session, "date": date, "verified": quote_found(x.quote_fr, sources.get(x.source, "")),
         "inUse": True, "note": "", "rule": None, "derivedFrom": []}
    state["statements"].append(s)
    return s


def _accept(state: dict, x: StatementX, session: str, sources: dict, date: str) -> None:
    single = x.predicate in VALUES or x.predicate == "ageAtEvent"
    before = [s for s in used(state) if s["subject"] == x.subject and s["predicate"] == x.predicate
              and s["object"] != x.object] if single else []
    new = _record(state, x, session, sources, date)
    if not before:
        return
    if x.predicate == "ageAtEvent" or any(s["session"] == session for s in before):
        new.update(inUse=False, note="Not used: another value was already stated")
    else:
        for s in before:
            s.update(inUse=False, note=f"Replaced in {session}")


def _resolve_onsets(state: dict) -> None:
    """An item has one start. Two bands or periods would make the ontology contradictory."""
    for s in state["statements"]:
        if s["note"] == CONFLICT:
            s.update(inUse=True, note="")
    for item in items(state):
        led = [s for s in used(state) if s["predicate"] == "ledTo" and s["object"] == item]
        aged = sorted(((not s["verified"], int(a), s["id"], s) for s in led if (a := value(state, s["subject"], "ageAtEvent")) is not None),
                      key=lambda t: t[:3])  # a checked quote wins over an unchecked one
        for _, age, _, s in aged[1:]:
            first = aged[0][1]
            if (band_of(age), period_of(age)) != (band_of(first), period_of(first)):
                s.update(inUse=False, note=CONFLICT)


def add(state: dict, entities: list, statements: list, session: str, sources: dict, date: str) -> None:
    for raw in entities:
        e = _parse(state, raw, EntityX)
        if e is None:
            continue
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,60}", e.id):
            _reject(state, raw, f"bad id '{e.id}'")
        else:
            state["entities"].setdefault(e.id, {"label": e.label, "session": session})
    parsed = [x for raw in statements if (x := _parse(state, raw, StatementX))]
    parsed.sort(key=lambda x: (x.predicate != "type", x.predicate != "ageAtEvent"))  # classes first
    for x in parsed:
        why = _problem(state, x)
        if why:
            _reject(state, x.model_dump(), why)
        else:
            _accept(state, x, session, sources, date)
    for e in [e for e in state["entities"] if not any(s["subject"] == e for s in state["statements"])]:
        _reject(state, {"entity": e}, "no accepted class")
        del state["entities"][e]
    _resolve_onsets(state)


def withdraw(state: dict, raw_list: list, session: str, sources: dict, date: str) -> None:
    for raw in raw_list:
        x = _parse(state, raw, WithdrawalX)
        if x is None:
            continue
        hits = [s for s in used(state) if (s["subject"], s["predicate"], s["object"]) == (x.subject, x.predicate, x.object)]
        if not hits:
            _reject(state, raw, "nothing to withdraw: this fact is not in the graph")
            continue
        for s in hits:
            s.update(inUse=False, note=f"Withdrawn in {session}: {x.reason}")
        _record(state, x, session, sources, date).update(inUse=False, note=f"Withdrawal: {x.reason}")
    drop_orphans(state, f"Not used: the item was withdrawn in {session}")
    _resolve_onsets(state)


def drop_orphans(state: dict, note: str) -> None:
    """A relation or value of something that no longer has a class cannot stay in use."""
    gone = {e for e in state["entities"] if kind(state, e) is None}
    for s in used(state):
        if s["subject"] in gone or s["object"] in gone and s["predicate"] in RELATIONS:
            s.update(inUse=False, note=note)


def start(data: dict, sources: dict, date: str) -> dict:
    state = {"session": "initial", "central_core": data["central_core"], "symptom_onset": data["symptom_onset"],
             "entities": {}, "statements": [], "rejected": []}
    add(state, data["entities"], data["statements"], "initial", sources, date)
    return state


def update(prev: dict, data: dict, session: str, sources: dict, date: str) -> dict:
    state = copy.deepcopy(prev)
    state.update(session=session, central_core=data["central_core"], rejected=[])
    withdraw(state, data["withdrawals"], session, sources, date)
    add(state, data["entities"], data["statements"], session, sources, date)
    return state


# --- Comparing two sessions ----------------------------------------------
def _score(state: dict, eid: str, predicate: str) -> int | None:
    v = value(state, eid, predicate)
    return None if v is None else VALUES[predicate].index(v)


def diff(old: dict, new: dict) -> dict:
    """Worked out from the two graphs, never taken from the LLM."""
    a, b = set(items(old)), set(items(new))
    label = lambda st, e: st["entities"][e]["label"]
    out = {"items": {"added": [], "removed": [], "strengthened": [], "weakened": []}, "links": {"added": [], "withdrawn": []}}
    out["items"]["added"] = [{"id": e, "label": label(new, e), "why": ""} for e in sorted(b - a)]
    out["items"]["removed"] = [{"id": e, "label": label(old, e), "why": ""} for e in sorted(a - b)]
    eased = lambda st, e: sum(1 for k in facts(st) if k[0] == e and k[1] == "eases")
    for e in sorted(a & b):
        why, move = [], 0
        for p in ("intensity", "frequency", "quality"):  # quality runs from good to poor
            x, y = _score(old, e, p), _score(new, e, p)
            if x is not None and y is not None and x != y:
                better_resource = p == "quality" and value(new, e, "polarity") == "resource"
                move += (x - y) if better_resource else (y - x)
                why.append(f"{p}: {VALUES[p][x]} to {VALUES[p][y]}")
        x, y = eased(old, e), eased(new, e)
        if x != y:
            move += y - x
            why.append(f"eases {x} to {y} items")
        if move:
            out["items"]["strengthened" if move > 0 else "weakened"].append({"id": e, "label": label(new, e), "why": ", ".join(why)})
    fa, fb = facts(old), facts(new)
    link = lambda k: {"subject": k[0], "predicate": k[1], "object": k[2]}
    out["links"]["added"] = [link(k) for k in sorted(fb) if k[1] in RELATIONS and k not in fa]
    out["links"]["withdrawn"] = [link(k) for k in sorted(fa) if k[1] in RELATIONS and k not in fb]
    return out
