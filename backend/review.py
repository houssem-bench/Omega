"""Practitioner decisions on statements, laid over a graph. The saved graph is never changed."""
from __future__ import annotations

import copy
import hashlib

from pydantic import ValidationError

from backend.onto import statements as st
from backend.onto.shared.values import VALUES
from backend.schema import StatementX

FIELDS = ["subject", "predicate", "object", "statedBy", "status", "source", "quote_fr", "quote_en"]


def key(s: dict) -> str:
    """Names a statement by what it says, so a decision still matches after a rebuild."""
    parts = [s[f] for f in ("session", "source", "subject", "predicate", "object")] + [st.normalise(s["quote_fr"])]
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def reviewable(s: dict) -> bool:
    return s["statedBy"] != "reasoner" and not s["note"].startswith("Withdrawal")


def apply(state: dict, decisions: dict[str, dict]) -> dict:
    out = copy.deepcopy(state)
    todo = []
    for s in out["statements"]:
        s["key"] = key(s)
        d = decisions.get(s["key"]) if reviewable(s) else None
        s["review"] = d["verdict"] if d else None
        if d and d["verdict"] in ("reject", "correct"):
            todo.append((s, d))
    for s, d in todo:
        if d["verdict"] == "reject":
            s.update(inUse=False, note=f"Rejected by practitioner: {d['reason']}")
            _restore_replaced(out, s)
        else:
            _correct(out, s, d["change"])
    if todo:
        st.drop_orphans(out, "Not used: rejected in review")
        st._resolve_onsets(out)
    return out


def _restore_replaced(state: dict, gone: dict) -> None:
    """A rejected new value gives the floor back to the one it had replaced."""
    if gone["predicate"] not in VALUES and gone["predicate"] != "ageAtEvent":
        return
    for s in state["statements"]:
        if (s["subject"], s["predicate"]) == (gone["subject"], gone["predicate"]) \
                and s["note"] == f"Replaced in {gone['session']}" and s["review"] not in ("reject", "correct"):
            s.update(inUse=True, note="")


def _correct(state: dict, old: dict, change: dict) -> None:
    raw = {f: old[f] for f in FIELDS} | {"object": change["object"], "status": change["status"], "statedBy": "practitioner"}
    try:
        x = StatementX.model_validate(raw)
    except ValidationError as e:
        raise ValueError(f"The correction is not valid: {e.errors()[0]['msg']}") from e
    if x.predicate == "type" and (old["object"] == "Event") != (x.object == "Event"):
        raise ValueError("An event cannot become an item, or the other way round.")
    old.update(inUse=False, note="Corrected by practitioner")
    why = st._problem(state, x)
    if why:
        raise ValueError(why)
    new = {**old, **x.model_dump(), "id": f"st_{len(state['statements']) + 1:03d}", "inUse": True, "note": "",
           "review": "correct"}
    new["key"] = key(new)
    state["statements"].append(new)
