"""Loops that keep a difficulty going, the resources that touch them, and why. Suggestions only: nothing is ranked."""
from __future__ import annotations

import re
import unicodedata

from backend import knowledge, pipeline, review
from backend.results import CERTAINTY
from backend.onto import shared as sh
from backend.onto import statements as st

COLOUR = {m.AXIS: m.COLOUR for m in sh.AXES}
NAME = {m.AXIS: m.NAME for m in sh.AXES}
QUOTED = ("quote_fr", "quote_en", "status", "statedBy", "source", "session", "verified", "inUse", "review", "note")


def loop_id(nodes: list[str]) -> str:
    return ">".join(nodes)


def _by_id(snap: dict) -> dict[str, dict]:
    return {s["id"]: s for s in snap["graph"]["statements"] + snap["analysis"]["inferred"]}


def chain(by_id: dict[str, dict], s: dict) -> list[dict]:
    """The statements from the sources that an inference rests on, followed through other inferences."""
    out, seen, todo = [], set(), list(s["derivedFrom"]) if s["statedBy"] == "reasoner" else [s["id"]]
    while todo:
        sid = todo.pop(0)
        if sid in seen or sid not in by_id:
            continue
        seen.add(sid)
        x = by_id[sid]
        if x["statedBy"] == "reasoner":
            todo.extend(x["derivedFrom"])
        else:
            out.append({"id": sid, "subject": x["subject"], "predicate": x["predicate"], "object": x["object"],
                        **{f: x.get(f) for f in QUOTED}})
    return out


def link(snap: dict, by_id: dict[str, dict], s: dict) -> dict:
    label = lambda e: snap["graph"]["entities"].get(e, {}).get("label", e)
    rule = s.get("rule")
    return {"subject": s["subject"], "subject_label": label(s["subject"]), "predicate": s["predicate"],
            "object": s["object"], "object_label": label(s["object"]), "status": s["status"], "rule": rule,
            "sentence": knowledge.SENTENCES.get(rule) if rule else None, "quotes": _distinct(chain(by_id, s))}


def _distinct(quotes: list[dict]) -> list[dict]:
    """One line per passage: several statements often quote the same words."""
    seen, out = set(), []
    for q in quotes:
        k = (q["source"], st.normalise(q["quote_fr"] or ""))
        if k not in seen:
            seen.add(k)
            out.append(q)
    return out


def _item(state: dict, e: str) -> dict:
    axes = st.axes(state, e)
    return {"id": e, "label": state["entities"].get(e, {}).get("label", e), "axes": [NAME[a] for a in axes],
            "colour": COLOUR[axes[0]] if axes else None}


def _resources(snap: dict, by_id: dict, nodes: set[str]) -> list[dict]:
    """Each resource that eases an item of the loop, with the rule's conclusion and the statements behind it."""
    found = [s for s in snap["analysis"]["inferred"] if s["predicate"] == "relevantToLoop" and s["object"] in nodes]
    found += [s for s in st.used(snap["graph"]) if s["predicate"] == "eases" and s["object"] in nodes]
    grouped: dict[str, list[dict]] = {}
    for s in found:
        grouped.setdefault(s["subject"], []).append(link(snap, by_id, s))
    return [{**_item(snap["graph"], r), "links": links} for r, links in grouped.items()]


def _why(snap: dict, by_id: dict, nodes: list[str]) -> list[dict]:
    """What makes it a loop: each cause along the cycle, and the rule's conclusion for two items."""
    steps = set(zip(nodes, nodes[1:] + nodes[:1]))
    found = [s for s in snap["analysis"]["inferred"] if s["predicate"] == "inMutualLoop"
             and (s["subject"], s["object"]) in steps]
    found += [s for s in st.used(snap["graph"]) if s["predicate"] == "causes" and (s["subject"], s["object"]) in steps]
    return [link(snap, by_id, s) for s in found]


# --- P2: points to work on, a draft from Claude anchored in the graph -------------
BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def _fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", plain.lower())


def named_items(graph: dict, items: list[str], text: str) -> list[str]:
    """Items whose label appears in the text as whole words, accents and case ignored."""
    low = _fold(text)
    return [e for e in items
            if re.search(rf"(?<!\w){re.escape(_fold(graph['entities'][e]['label']))}(?!\w)", low)]


def sections(text: str) -> list[dict]:
    """Headings and the points under them. A quoted line (the sample warning) is left out."""
    out = [{"heading": "", "points": []}]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(">"):
            continue
        heading = line.startswith("#") or re.fullmatch(r"\*\*[^*]+\*\*:?", line) or (line.endswith(":") and len(line) < 80)
        clean = BULLET.sub("", line.lstrip("#").strip()).replace("*", "").strip()
        if heading:
            out.append({"heading": clean.rstrip(":"), "points": []})
        elif clean:
            out[-1]["points"].append(clean)
    return [s for s in out if s["points"]]


def _anchor(snap: dict, by_id: dict, e: str) -> dict:
    graph, inferred = snap["graph"], snap["analysis"]["inferred"]
    kinds = [s for s in st.used(graph) if s["subject"] == e and s["predicate"] == "type" and s["statedBy"] != "reasoner"]
    statuses = [s["status"] if s["verified"] else "Uncertain" for s in kinds]
    helpers = {s["subject"] for s in st.used(graph) + inferred if s["predicate"] in ("eases", "relevantToLoop") and s["object"] == e}
    return {**_item(graph, e), "status": min(statuses, key=CERTAINTY.index) if statuses else None,
            "loops": [loop_id(l["nodes"]) for l in snap["analysis"]["loops"] if e in l["nodes"]],
            "resources": [_item(graph, r) for r in sorted(helpers)],
            "quotes": _distinct([q for s in kinds for q in chain(by_id, s)])}


def points(snap: dict, by_id: dict) -> dict | None:
    text = snap.get("points")
    if not text:
        return None  # a version saved before P2 existed: make precompute adds it
    step = next((s for s in snap["trace"] if s["name"] == pipeline.P2), {})
    items = st.items(snap["graph"])
    anchors: dict[str, dict] = {}

    def point(line: str) -> dict:
        found = named_items(snap["graph"], items, line)
        for e in found:
            anchors.setdefault(e, _anchor(snap, by_id, e))
        return {"text": line, "anchors": [anchors[e] for e in found]}

    return {"badge": step.get("badge"), "draft": True,
            "sections": [{"heading": s["heading"], "points": [point(p) for p in s["points"]]} for s in sections(text)]}


def describe(snap: dict, notes: dict[str, dict] | None = None) -> dict:
    notes = notes or {}
    graph, by_id = snap["graph"], _by_id(snap)
    loops = []
    for loop in snap["analysis"]["loops"]:
        nodes = loop["nodes"]
        roots = [link(snap, by_id, s) for s in snap["analysis"]["inferred"]
                 if s["predicate"] == "childhoodRootOf" and s["object"] in nodes]
        loops.append({"id": loop_id(nodes), "items": [_item(graph, e) for e in nodes],
                      "why": _why(snap, by_id, nodes),
                      "resources": _resources(snap, by_id, set(nodes)), "roots": roots,
                      "note": notes.get(loop_id(nodes))})
    live = {l["id"] for l in loops}
    return {"session": graph["session"], "loops": loops, "points": points(snap, by_id),
            "under_used": [_item(graph, e) for e in snap["analysis"]["under_used"]],
            "orphans": [n for k, n in notes.items() if k not in live],
            "sample": any(t.get("badge") == "sample" for t in snap["trace"])}


def for_participant(pid: str, notes: dict[str, dict] | None = None) -> dict:
    """The latest version, with the practitioner's review decisions applied."""
    snap = review.effective(pid, pipeline.available(pid)[-1])
    return describe(snap, notes)
