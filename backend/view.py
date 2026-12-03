"""Turn a snapshot into what the page draws."""
from __future__ import annotations

from backend.onto import shared as sh
from backend.onto import statements as st
from backend.onto.shared.values import VALUES

DRAWN = ["inMutualLoop", "crossAxisLink", "childhoodRootOf", "relevantToLoop"]  # inferred links shown on the graph


def event_order(events: list[str], inferred: list[dict]) -> list[str]:
    """Events in the order given by `before`. Events the reasoner could not place come last."""
    pairs = {(s["subject"], s["object"]) for s in inferred if s["predicate"] == "before"}  # two rules can give the same fact
    after = {e: sum(a == e for a, _ in pairs) for e in events}
    prior = {e: sum(b == e for _, b in pairs) for e in events}
    return sorted(events, key=lambda e: (after[e] + prior[e] == 0, -after[e], prior[e], e))


def graph(snap: dict) -> dict:
    state, inferred = snap["graph"], snap["analysis"]["inferred"]
    facts = st.facts(state)
    everything = state["statements"] + inferred
    got = lambda e, p: next((s["object"] for s in inferred if s["subject"] == e and s["predicate"] == p), None)
    has = lambda e, c: any(s["subject"] == e and s["predicate"] == "type" and s["object"] == c for s in inferred)

    nodes = []
    order = event_order(st.events(state), inferred)
    for e in [*order, *st.items(state)]:
        kinds = st.types(state, e)
        status = min((facts[(e, "type", t)]["status"] for t in kinds), key=sh.STATUSES.index)
        age = st.value(state, e, "ageAtEvent")
        nodes.append({
            "id": e, "label": state["entities"][e]["label"], "session": state["entities"][e]["session"],
            "kind": st.kind(state, e), "classes": kinds, "axes": st.axes(state, e), "status": status,
            "values": {p: v for p in VALUES if (v := st.value(state, e, p))},
            "age": int(age) if age is not None else None, "band": got(e, "inAgeBand"), "period": got(e, "inPeriod"),
            "resource": has(e, "Resource"), "highBurden": has(e, "HighBurden"), "inLoop": has(e, "InLoop"),
            "unverified": any(not s["verified"] for s in st.used(state) if s["subject"] == e),
            "statements": [s["id"] for s in everything if s["subject"] == e or s["object"] == e]})

    links = [{"source_id": s, "target_id": o, "relation": p, "status": x["status"], "inferred": False, "rule": None}
             for (s, p, o), x in facts.items() if p in sh.RELATIONS]
    seen = set()
    for s in inferred:
        ends = (s["subject"], s["object"])
        if s["predicate"] in DRAWN and not (s["predicate"] == "inMutualLoop" and ends[::-1] in seen):
            seen.add(ends if s["predicate"] == "inMutualLoop" else None)
            links.append({"source_id": ends[0], "target_id": ends[1], "relation": s["predicate"], "status": s["status"],
                          "inferred": True, "rule": s["rule"]})
    return {"session": snap["session"], "central_core": state["central_core"], "nodes": nodes, "links": links,
            "statements": everything, "rejected": state["rejected"], "events": order, "diff": snap["diff"],
            "analysis": {k: v for k, v in snap["analysis"].items() if k != "inferred"}, "schema": schema()}


def schema() -> dict:
    return {"axes": [{"id": m.AXIS, "name": m.NAME, "colour": m.COLOUR, "classes": list(m.CLASSES)} for m in sh.AXES],
            "bands": sh.BANDS, "periods": sh.PERIODS, "values": VALUES, "statuses": sh.STATUSES}
