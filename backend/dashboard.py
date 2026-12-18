"""One page of figures: the participant, the review, how well inferences are explained, and BFO coverage."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

from backend import knowledge, pipeline, reason, results, review
from backend.onto import bfo
from backend.onto import shared as sh
from backend.onto import statements as st
from backend.treatments import chain

CONCEPT_STATES = ("pending", "map", "child", "reject")


def participant(pid: str, snap: dict) -> dict:
    graph = snap["graph"]
    per_axis = Counter(a for e in st.items(graph) for a in st.axes(graph, e))
    sourced = [s for s in st.used(graph) if s["statedBy"] != "reasoner"]
    return {"sessions": len(pipeline.available(pid)), "items": len(st.items(graph)),
            "items_by_axis": {m.NAME: per_axis.get(m.AXIS, 0) for m in sh.AXES},
            "loops": len(snap["analysis"]["loops"]),
            "statements_by_status": {c: sum(s["status"] == c for s in sourced) for c in results.CERTAINTY},
            "inferred": len(snap["analysis"]["inferred"])}


def _kept(row: dict) -> float | None:
    """Accepted one by one, out of those decided one by one: the Results table's figure."""
    read = row["accepted"] + row["rejected"] + row["corrected"]
    return round(row["accepted"] / read, 3) if read else None


def review_rates(summary: dict) -> dict:
    return {**summary, "kept_when_read": [{"certainty": r["name"], "rate": _kept(r)} for r in summary["by_certainty"]]}


def explainability(raw: dict, effective: dict) -> dict:
    """Per rule: what it concluded, what loses a support once rejections apply, and what rests only on checked quotes."""
    raw_by_id = {s["id"]: s for s in raw["graph"]["statements"] + raw["analysis"]["inferred"]}
    eff_by_id = {s["id"]: s for s in effective["graph"]["statements"] + effective["analysis"]["inferred"]}
    dropped = {s["id"] for s in effective["graph"]["statements"] if not s["inUse"] and raw_by_id.get(s["id"], {}).get("inUse")}
    kept = {(s["subject"], s["predicate"], s["object"]) for s in effective["analysis"]["inferred"]}

    def loses(s: dict) -> bool:
        return (s["subject"], s["predicate"], s["object"]) not in kept or any(q["id"] in dropped for q in chain(raw_by_id, s))

    def quoted(s: dict) -> bool:
        sources = chain(eff_by_id, s)
        return bool(sources) and all(q["verified"] is True and q["inUse"] for q in sources)

    swrl = {r["id"]: r for r in reason.load_rules()}
    owl = sorted({s["rule"] for s in raw["analysis"]["inferred"] + effective["analysis"]["inferred"]} - set(swrl) - {None})
    rows = []
    for rid in [*swrl, *owl]:
        made = [s for s in raw["analysis"]["inferred"] if s["rule"] == rid]
        now = [s for s in effective["analysis"]["inferred"] if s["rule"] == rid]
        about = ({"kind": "SWRL", "family": swrl[rid]["family"], "sentence": knowledge.SENTENCES[rid]} if rid in swrl
                 else {"kind": "OWL", "family": "OWL", "sentence": f"An OWL axiom of the schema ({rid.removeprefix('OWL-')})."})
        rows.append({"rule": rid, **about, "made": len(made), "kept": len(now),
                     "lose_support": sum(map(loses, made)), "fully_quoted": sum(map(quoted, now))})
    total = {k: sum(r[k] for r in rows) for k in ("made", "kept", "lose_support", "fully_quoted")}
    return {"rules": rows, "total": total}


@lru_cache(maxsize=1)
def forbidden_pairs() -> frozenset[tuple[str, str]]:
    """Cross-axis pairs BFO forbids on one item. HermiT runs once per process."""
    return frozenset(bfo.multi_axis_conflicts())


def ontology(snap: dict) -> dict:
    graph = snap["graph"]
    mapped = [c for c, t in bfo.MAPPING.items() if t is not None]
    bad = forbidden_pairs()
    conflicts = []
    for e in st.items(graph):
        classes = st.types(graph, e)
        conflicts += [{"item": e, "label": graph["entities"][e]["label"], "pair": [a, b]}
                      for i, a in enumerate(classes) for b in classes[i + 1:] if (a, b) in bad or (b, a) in bad]
    return {"mapped": len(mapped), "classes": len(bfo.MAPPING),
            "left_open": sorted(c for c, t in bfo.MAPPING.items() if t is None),
            "forbidden_pairs": len(bad), "conflicts": conflicts}


def build(pid: str, concepts: dict | None = None) -> dict:
    latest = pipeline.available(pid)[-1]
    raw, effective = pipeline.load(pid, latest), review.effective(pid, latest)
    return {"session": latest, "participant": participant(pid, effective),
            "review": review_rates(results.summary(pid)), "explainability": explainability(raw, effective),
            "ontology": ontology(effective), "concepts": concepts or dict.fromkeys(CONCEPT_STATES, 0),
            "sample": any(t.get("badge") == "sample" for t in raw["trace"])}
