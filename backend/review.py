"""Practitioner decisions on statements, laid over a graph. The saved graph is never changed."""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import date

from pydantic import ValidationError

from backend import config, pipeline, reason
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


def _marked(state: dict, decisions: dict[str, dict]) -> dict:
    """A copy where each statement carries its key and the decision taken on it. Nothing else changes."""
    out = copy.deepcopy(state)
    for s in out["statements"]:
        s["key"] = key(s)
        d = decisions.get(s["key"]) if reviewable(s) else None
        s["review"] = d["verdict"] if d else None
    return out


def apply(state: dict, decisions: dict[str, dict], strict: str | None = None) -> dict:
    """A correction that no longer fits is skipped and marked. It raises only for the key in `strict`."""
    out = _marked(state, decisions)
    todo = [s for s in out["statements"] if s["review"] in ("reject", "correct")]
    for s in out["statements"]:
        s["was"] = (s["inUse"], s["note"])  # as the sources left it, before any decision
    for s in todo:
        d = decisions[s["key"]]
        if d["verdict"] == "reject":
            s.update(inUse=False, note=f"Rejected by practitioner: {d['reason']}")
            if s["was"][0]:
                _restore_replaced(out, s)
        elif not s["was"][0]:
            s["stale"] = "Correction not applied: a later session changed this."
        else:
            try:
                _correct(out, s, d["change"])
            except ValueError as e:
                if s["key"] == strict:
                    raise
                s["stale"] = f"Correction not applied: {e}"
    for s in out["statements"]:
        s.pop("was", None)
    if todo:
        st.drop_orphans(out, "Not used: rejected in review")
        st._resolve_onsets(out)
    return out


def _restore_replaced(state: dict, gone: dict) -> None:
    """A rejected new value gives the floor back to the one it had replaced."""
    if gone["predicate"] not in VALUES and gone["predicate"] != "ageAtEvent":
        return
    for s in state["statements"]:
        if (s["subject"], s["predicate"]) != (gone["subject"], gone["predicate"]) \
                or s["was"][1] != f"Replaced in {gone['session']}":
            continue
        if s["review"] == "reject":
            _restore_replaced(state, s)  # also rejected, so go one further back
        elif s["review"] != "correct":
            s.update(inUse=True, note="")


def _correct(state: dict, old: dict, change: dict) -> None:
    raw = {f: old[f] for f in FIELDS} | {"object": change["object"], "status": change["status"], "statedBy": "practitioner"}
    try:
        x = StatementX.model_validate(raw)
    except ValidationError as e:
        raise ValueError(f"The correction is not valid: {e.errors()[0]['msg']}") from e
    if x.predicate == "type" and (old["object"] == "Event") != (x.object == "Event"):
        raise ValueError("An event cannot become an item, or the other way round.")
    before = (old["inUse"], old["note"])
    old.update(inUse=False, note="Corrected by practitioner")
    why = st._problem(state, x)
    if why:
        old.update(inUse=before[0], note=before[1])
        raise ValueError(why)
    new = {**old, **x.model_dump(), "id": f"st_{len(state['statements']) + 1:03d}", "inUse": True, "note": "",
           "review": "correct", "replaces": old["key"]}
    new.pop("was", None)
    new["key"] = key(new)
    state["statements"].append(new)


# --- Saved decisions ---------------------------------------------------------
def _file(pid: str):
    return config.REVIEWS / f"{pid}.json"


def load(pid: str) -> dict[str, dict]:
    path = _file(pid)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
    except (OSError, ValueError, AssertionError) as e:
        raise pipeline.PipelineError(f"The saved review decisions are damaged: reviews/{pid}.json") from e
    return data


def save(pid: str, decisions: dict[str, dict]) -> None:
    path = _file(pid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(decisions, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# --- The reviewed version ----------------------------------------------------
_MEMO: dict[tuple, dict] = {}


def effective(pid: str, session: str, strict: bool = False) -> dict | None:
    """The saved version of a session with the decisions applied and reasoned again.

    If reasoning fails, pages still get the saved version with a warning, so a decision can be undone."""
    snap = pipeline.load(pid, session)
    decisions = load(pid)
    if snap is None or not decisions:
        return snap
    changing = {k: d for k, d in decisions.items() if d["verdict"] != "accept"}
    if not changing:  # accepting changes no fact, so there is nothing to reason again
        return {**snap, "graph": _marked(snap["graph"], decisions)}
    k = (str(pipeline.snapshot_path(pid, session)), pipeline.snapshot_path(pid, session).stat().st_mtime_ns,
         json.dumps(changing, sort_keys=True))
    if k in _MEMO:
        return _with_accepted(_MEMO[k], decisions)
    graph = apply(snap["graph"], changing)
    analysis = reason.analyse(graph, pid)
    steps = [{**s, "badge": "local"} for s in analysis.pop("steps")]
    failed = next((s["name"] for s in steps if not s["ok"]), None)
    if failed:
        message = f"The reasoning step '{failed}' failed, so the review could not be applied."
        if strict:
            raise pipeline.PipelineError(message)
        return {**snap, "graph": _marked(snap["graph"], decisions), "warning": message}
    have = pipeline.available(pid)
    at = have.index(session)
    diff = pipeline.compare(effective(pid, have[at - 1], strict), graph, analysis) if at else snap["diff"]
    trace = [t for t in snap["trace"] if t.get("prompt") or t["name"] == "PDF parse"] + steps
    if len(_MEMO) > 30:
        _MEMO.clear()
    _MEMO[k] = out = {**snap, "graph": graph, "analysis": analysis, "diff": diff, "trace": trace}
    return _with_accepted(out, decisions)


def _with_accepted(snap: dict, decisions: dict[str, dict]) -> dict:
    accepted = {k for k, d in decisions.items() if d["verdict"] == "accept"}
    if not accepted:
        return snap
    statements = [{**s, "review": "accept"} if s["key"] in accepted else s for s in snap["graph"]["statements"]]
    return {**snap, "graph": {**snap["graph"], "statements": statements}}


def accept(pid: str, keys: list[str]) -> int:
    """Mark several statements as checked. Those already decided, unused or unknown are left alone."""
    decisions = load(pid)
    usable = {s["key"] for session in pipeline.available(pid)
              for s in _marked(pipeline.load(pid, session)["graph"], {})["statements"] if reviewable(s) and s["inUse"]}
    fresh = [k for k in dict.fromkeys(keys) if k in usable and k not in decisions]
    for k in fresh:
        decisions[k] = {"verdict": "accept", "reason": "", "change": None, "bulk": True, "date": date.today().isoformat()}
    if fresh:
        save(pid, decisions)
    return len(fresh)


def decide(pid: str, key: str, verdict: str, reason_text: str = "", change: dict | None = None) -> dict:
    """Record one decision. If the graph cannot be rebuilt with it, it is not kept."""
    before = load(pid)
    have = pipeline.available(pid)
    raw = {session: _marked(pipeline.load(pid, session)["graph"], {}) for session in have}
    holding = {session: s for session, g in raw.items() for s in g["statements"] if s["key"] == key}
    if not holding:
        raise KeyError(key)
    if not all(reviewable(s) for s in holding.values()):
        raise ValueError("This statement cannot be reviewed.")
    reason_text = reason_text.strip()
    if verdict == "reject" and not reason_text:
        raise ValueError("Give a reason for rejecting it.")
    if verdict == "correct" and not (change and change.get("object") and change.get("status")):
        raise ValueError("Say what the corrected statement should be.")
    after = dict(before)
    if verdict == "undo":
        after.pop(key, None)
    else:
        after[key] = {"verdict": verdict, "reason": reason_text, "change": change if verdict == "correct" else None,
                      "date": date.today().isoformat()}
    if verdict == "correct":
        for session in holding:
            apply(raw[session], after, strict=key)  # refuses a correction that does not fit
    save(pid, after)
    try:
        index = {x: effective(pid, x, strict=verdict != "undo")["analysis"]["index"] for x in have}
    except Exception:
        save(pid, before)
        raise
    return {"index": index}
