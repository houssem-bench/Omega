"""The shared ontology, described for the Knowledge page."""
from __future__ import annotations

from backend import reason
from backend.onto import shared as sh
from backend.onto import statements as st
from backend.onto.bfo import MAPPING
from backend.onto.shared.values import VALUES

def alignment(name: str) -> dict:
    """Where a class sits in BFO, read from the bridge. The demo's reasoners never load the bridge."""
    target = MAPPING.get(name)
    if target is None:
        return {"term": "left open", "kind": "not attached to BFO yet"}
    term, label, _ = target
    prefix, number = term.split("_", 1)
    return {"term": f"{prefix}:{number} {label}", "kind": f"parent in {prefix}"}
RELATION_TEXT = {
    "ledTo": "an event led to something",
    "causes": "one thing causes another, as stated or supposed",
    "eases": "a resource makes something lighter",
    "causesIndirectly": "a chain of causes",
    "before": "one event happened before another",
    "after": "one event happened after another",
    "inAgeBand": "the age band where it started",
    "inPeriod": "childhood, adolescence or adulthood",
    "inMutualLoop": "two things that feed each other",
    "crossAxisLink": "a cause that goes from one axis to another",
    "childhoodRootOf": "something from childhood that feeds a loop",
    "relevantToLoop": "a resource that touches a loop",
}
INFERRED_ENDS = {
    "causesIndirectly": ("Item", "Item"), "before": ("Event", "Event"), "after": ("Event", "Event"),
    "inAgeBand": ("Event or Item", "AgeBand"), "inPeriod": ("Event or Item", "Period"),
    "inMutualLoop": ("Item", "Item"), "crossAxisLink": ("Item", "Item"),
    "childhoodRootOf": ("Item", "Item"), "relevantToLoop": ("Item", "Item"),
}
DEFINED = {"Resource": "an item whose polarity is resource",
           "HighBurden": "an item that is severe, or moderate and often"}


def _sentences() -> dict[str, str]:
    out = {f"AB{i}": f"An event at age {a} is placed in that age band."
           for i, a in enumerate(["5-9", "10-14", "15-19", "20-24"], 1)}
    out["AB5"] = "An event at age 25 or over is placed in the 25+ band."
    out |= {"PE1": "An event before 15 belongs to childhood.",
            "PE2": "An event from 15 to 19 belongs to adolescence.",
            "PE3": "An event from 20 belongs to adulthood.",
            "IN1": "What an event led to takes the event's age band.",
            "IN2": "What an event led to takes the event's period.",
            "TE1": "An event in an earlier age band comes before one in a later band.",
            "TE2": "An event at a younger age comes before one at an older age.",
            "LO1": "Two things that cause each other form a mutual loop.",
            "LO2": "Something that ends up causing itself is in a loop.",
            "LO3": "A resource that eases something in a loop is relevant to that loop.",
            "LO4": "Something from childhood that causes an item in a loop is a childhood root of it."}
    pairs = [("social", "mental"), ("social", "physical"), ("mental", "social"), ("mental", "physical"),
             ("physical", "social"), ("physical", "mental")]
    out |= {f"XA{i}": f"A direct cause from the {a} axis to the {b} axis is a cross-axis link."
            for i, (a, b) in enumerate(pairs, 1)}
    return out


SENTENCES = _sentences()


def describe(snap: dict) -> dict:
    graph = snap["graph"]
    items = st.items(graph)
    label = lambda e: graph["entities"][e]["label"]
    typed = lambda c: sorted(label(e) for e in items if c in st.types(graph, e))
    worked_out = lambda c: sorted({label(s["subject"]) for s in snap["analysis"]["inferred"]
                                   if s["predicate"] == "type" and s["object"] == c})
    relation = lambda name, ends, inferred: {"name": name, "from": ends[0], "to": ends[1],
                                             "meaning": RELATION_TEXT[name], "inferred": inferred}
    return {
        "axes": [{"id": m.AXIS, "name": m.NAME, "colour": m.COLOUR,
                  "classes": [{"name": c, "definition": text, "items": typed(c), "alignment": alignment(c)}
                              for c, text in m.CLASSES.items()]} for m in sh.AXES],
        "defined": [{"name": n, "definition": text, "items": worked_out(n)} for n, text in DEFINED.items()],
        "relations": [relation(n, e, False) for n, e in sh.RELATIONS.items()]
                     + [relation(n, INFERRED_ENDS[n], True) for n in sh.INFERRED],
        "values": VALUES,
        "rules": [{"id": r["id"], "family": r["family"], "cap": r["status_cap"], "sentence": SENTENCES[r["id"]],
                   "swrl": r["swrl"]} for r in reason.load_rules()],
    }
