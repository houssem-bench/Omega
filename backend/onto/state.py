"""The case graph as plain data: start it, update it, compare two versions."""
from __future__ import annotations

import copy
import re
import unicodedata

from backend.schema import Extraction, Update

SESSIONS = ["initial", "session_02", "session_03"]


def normalise(text: str) -> str:
    """Ignore case, accents' encoding, quote marks and spacing when comparing."""
    text = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    text = re.sub(r"[«»\"\u201c\u201d*]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_found(quote: str, source_text: str) -> bool:
    q = normalise(quote)
    return len(q) >= 4 and q in normalise(source_text)


def _node(n, session: str, sources: dict[str, str]) -> dict:
    d = n.model_dump()
    d["first_session"] = session
    d["verified"] = quote_found(n.quote_fr, sources.get(n.source, ""))
    d["evidence"] = [{"fr": n.quote_fr, "en": n.quote_en, "source": n.source,
                      "session": session, "verified": d["verified"]}]
    return d


def _key(l: dict) -> tuple:
    return (l["source_id"], l["relation"], l["target_id"])


def _add_links(state: dict, links, session: str) -> None:
    """Add links; a link to a node that does not exist is reported, not hidden."""
    known = {n["id"] for n in state["nodes"]}
    have = {_key(l) for l in state["links"]}
    for l in links:
        d = {**l.model_dump(), "first_session": session}
        if d["source_id"] not in known or d["target_id"] not in known:
            state["warnings"].append(f"Link skipped, unknown node: {' '.join(_key(d))}")
        elif d["source_id"] == d["target_id"]:
            state["warnings"].append(f"Link skipped, points at itself: {d['source_id']}")
        elif _key(d) in have:
            state["warnings"].append(f"Link skipped, already there: {' '.join(_key(d))}")
        else:
            have.add(_key(d))
            state["links"].append(d)


def start(x: Extraction, sources: dict[str, str]) -> dict:
    state = {"session": "initial", "central_core": x.central_core,
             "symptom_onset": x.symptom_onset, "nodes": [], "links": [], "warnings": []}
    seen = set()
    for n in x.nodes:
        if n.id in seen:
            state["warnings"].append(f"Node skipped, id used twice: {n.id}")
            continue
        seen.add(n.id)
        state["nodes"].append(_node(n, "initial", sources))
    _add_links(state, x.links, "initial")
    return state


def apply(prev: dict, u: Update, session: str, sources: dict[str, str]) -> dict:
    state = copy.deepcopy(prev)
    state.update(session=session, central_core=u.central_core, warnings=[])
    by_id = {n["id"]: n for n in state["nodes"]}
    for n in u.added_nodes:
        if n.id in by_id:
            state["warnings"].append(f"Node skipped, already there: {n.id}")
            continue
        by_id[n.id] = _node(n, session, sources)
        state["nodes"].append(by_id[n.id])
    for c in u.node_changes:
        node = by_id.get(c.id)
        if node is None:
            state["warnings"].append(f"Change skipped, unknown node: {c.id}")
            continue
        ok = quote_found(c.quote_fr, sources.get(c.source, ""))
        node["evidence"].append({"fr": c.quote_fr, "en": c.quote_en, "source": c.source,
                                 "session": session, "verified": ok})
        node["strength"] = c.strength
        if c.change == "removed":
            state["nodes"] = [n for n in state["nodes"] if n["id"] != c.id]
            state["links"] = [l for l in state["links"] if c.id not in (l["source_id"], l["target_id"])]
    links = {_key(l): l for l in state["links"]}
    for c in u.link_changes:
        link = links.get((c.source_id, c.relation, c.target_id))
        if link is None:
            state["warnings"].append(f"Change skipped, unknown link: {c.source_id} {c.relation} {c.target_id}")
        elif c.change == "removed":
            state["links"] = [l for l in state["links"] if l is not link]
        else:
            link["strength"] = c.strength
    _add_links(state, u.added_links, session)
    return state


def diff(old: dict, new: dict) -> dict:
    """What changed, worked out from the two graphs (not taken from the LLM)."""
    def split(a: dict, b: dict, show) -> dict:
        both = [k for k in b if k in a]
        return {
            "added": [show(b[k]) for k in b if k not in a],
            "removed": [show(a[k]) for k in a if k not in b],
            "strengthened": [show(b[k]) for k in both if b[k]["strength"] > a[k]["strength"]],
            "weakened": [show(b[k]) for k in both if b[k]["strength"] < a[k]["strength"]],
        }
    return {
        "nodes": split({n["id"]: n for n in old["nodes"]}, {n["id"]: n for n in new["nodes"]},
                       lambda n: {"id": n["id"], "label": n["label"], "strength": n["strength"]}),
        "links": split({_key(l): l for l in old["links"]}, {_key(l): l for l in new["links"]},
                       lambda l: {"source_id": l["source_id"], "relation": l["relation"],
                                  "target_id": l["target_id"], "strength": l["strength"]}),
    }
