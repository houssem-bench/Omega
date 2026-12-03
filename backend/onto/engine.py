"""Put one version of the graph into Owlready2, reason over it, and score it."""
from __future__ import annotations

import os
import threading
import time

import backend.config  # noqa: F401  (loads .env before JAVA_EXE is read)
import networkx as nx
import owlready2 as ow

if os.environ.get("JAVA_EXE"):
    ow.JAVA_EXE = os.environ["JAVA_EXE"]

IRI = "http://example.org/project1984.owl#"
LOCK = threading.Lock()  # Owlready2 and its Java calls run one at a time.
LEVELS = ["Archaic", "Affective", "Symbolic", "Cognitive", "Identity"]
STATUS_WEIGHT = {"ReportedFact": 1.0, "ReasonableInference": 0.7, "ClinicalHypothesis": 0.4, "Uncertain": 0.2}
CATEGORIES = ["Symptom", "Emotion", "Cognition", "Behaviour", "Context", "Resource", "LifeEvent"]

# None of these rules uses a SWRL built-in, so HermiT could load them too.
# They are still added after HermiT has run, as the brief asks.
RULES = {
    "mutual_maintains": "maintains(?a, ?b), maintains(?b, ?a), differentFrom(?a, ?b) -> inMutualLoop(?a, ?b)",
    "mutual_mixed": "maintains(?a, ?b), triggers(?b, ?a), differentFrom(?a, ?b) -> inMutualLoop(?a, ?b)",
    "lever": "supports(?r, ?a), maintains(?a, ?b) -> leverOn(?r, ?b)",
}
LINK = "(:maintains|:triggers)"
# Nodes are typed Symptom, Emotion..., so the query climbs up to Node.
ON_LOOP_QUERY = f"""PREFIX : <{IRI}>
SELECT DISTINCT ?x {{ ?x a ?c . ?c rdfs:subClassOf* :Node . ?x {LINK} ?y . ?y {LINK}* ?x . }}"""


def loop_query(n: int) -> str:
    """All loops of exactly n steps over maintains/triggers."""
    v = [f"?n{i}" for i in range(n)]
    steps = " ".join(f"{v[i]} {LINK} {v[(i + 1) % n]} ." for i in range(n))
    pairs = " && ".join(f"{v[i]} != {v[j]}" for i in range(n) for j in range(i + 1, n))
    return f"PREFIX : <{IRI}>\nSELECT DISTINCT {' '.join(v)} {{ {steps} FILTER({pairs}) }}"


def build(state: dict):
    """A fresh, separate world per version, so versions can never mix."""
    world = ow.World()
    onto = world.get_ontology(IRI)
    with onto:
        class Node(ow.Thing): pass
        class PsycheLevel(ow.Thing): pass
        class EpistemicStatus(ow.Thing): pass
        cats = {c: type(c, (Node,), {}) for c in CATEGORIES}
        ow.AllDisjoint(list(cats.values()))
        class atLevel(Node >> PsycheLevel): pass
        class hasStatus(Node >> EpistemicStatus): pass
        for p in ("maintains", "triggers", "protectsAgainst", "supports", "linkedTo", "inMutualLoop", "leverOn"):
            type(p, (ow.ObjectProperty,), {"domain": [Node], "range": [Node]})
        for p in ("firstSession", "sourceDocument", "quoteFr", "quoteEn"):
            type(p, (ow.DataProperty,), {"domain": [Node], "range": [str]})
        class nodeStrength(Node >> int): pass
        class quoteVerified(Node >> bool): pass
        for p in ("strength", "epistemicStatus", "provenance"):
            type(p, (ow.AnnotationProperty,), {})
        levels = {l: PsycheLevel(l) for l in LEVELS}
        statuses = {s: EpistemicStatus(s) for s in STATUS_WEIGHT}

        class SomaticSymptom(cats["Symptom"]):
            equivalent_to = [cats["Symptom"] & atLevel.value(levels["Archaic"])]

        class UnderUsedResource(cats["Resource"]):
            equivalent_to = [cats["Resource"] & onto.supports.max(1, Node)]

        ind = {}
        for n in state["nodes"]:
            x = cats[n["category"]]("n_" + n["id"])
            x.label = [n["label"]]
            x.atLevel = [levels[l] for l in n["levels"]]
            x.hasStatus = [statuses[n["status"]]]
            x.nodeStrength, x.quoteVerified = [n["strength"]], [n["verified"]]
            x.firstSession, x.sourceDocument = [n["first_session"]], [n["source"]]
            x.quoteFr, x.quoteEn = [n["quote_fr"]], [n["quote_en"]]
            ind[n["id"]] = x
        for l in state["links"]:
            s, t, prop = ind[l["source_id"]], ind[l["target_id"]], onto[l["relation"]]
            getattr(s, l["relation"]).append(t)
            onto.strength[s, prop, t] = [l["strength"]]
            onto.epistemicStatus[s, prop, t] = [l["status"]]
            onto.provenance[s, prop, t] = [f"{l['source']} / {l['first_session']}"]
        if len(ind) > 1:
            ow.AllDifferent(list(ind.values()))
    return world, onto, ind


def analyse(state: dict, on_step=lambda name, info: None) -> dict:  # info is None when a step starts
    """Run every reasoning step. Each one is timed and reported."""
    with LOCK:
        return _analyse(state, on_step)


def _analyse(state: dict, on_step) -> dict:
    steps: list[dict] = []
    ids = lambda xs: sorted(x.name[2:] for x in xs if x.name.startswith("n_"))

    def step(name: str, fn):
        on_step(name, None)
        t = time.perf_counter()
        try:
            out, ok = fn(), True
        except Exception as e:  # shown in the app, never hidden
            out, ok = {"error": f"{type(e).__name__}: {str(e)[:300]}"}, False
        info = {"name": name, "ok": ok, "ms": round((time.perf_counter() - t) * 1000), "result": out}
        steps.append(info)
        on_step(name, info)
        return out if ok else None

    made = {}

    def do_build():
        made["world"], made["onto"], made["ind"] = build(state)
        return {"individuals": len(made["ind"]), "links": len(state["links"])}

    if step("Owlready2 assert", do_build) is None:
        return {"steps": steps, "loops": [], "under_used": [], "somatic": [], "central": None, "index": None}
    world, onto, ind = made["world"], made["onto"], made["ind"]

    def hermit():
        with onto:
            ow.sync_reasoner_hermit(world, debug=0)
        bad = [c.name for c in world.inconsistent_classes()]
        return {"consistent": not bad, "inconsistent_classes": bad,
                "SomaticSymptom": ids(onto.SomaticSymptom.instances())}

    def pellet():
        with onto:
            for text in RULES.values():
                ow.Imp().set_as_rule(text)
            ow.sync_reasoner_pellet(world, infer_property_values=True, debug=0)
        fired = {p: sorted([s, t] for s, x in ind.items() for t in ids(getattr(x, p)))
                 for p in ("inMutualLoop", "leverOn")}
        return {"rules": RULES, "bindings": fired}

    def sparql():
        raw = lambda q: [[v.name[2:] for v in r] for r in world.sparql(q)]
        on_loop, loops, seen = sorted(r[0] for r in raw(ON_LOOP_QUERY)), [], set()
        for n in (2, 3, 4, 5):
            for row in raw(loop_query(n)):
                k = row.index(min(row))
                turned = tuple(row[k:] + row[:k])  # same loop, whichever node it starts at
                if turned not in seen:
                    seen.add(turned)
                    loops.append(list(turned))
        return {"nodes_on_a_loop": on_loop, "loops": loops,
                "queries": [ON_LOOP_QUERY, loop_query(3)]}

    def closed():
        # A second, rule-free world: closing it must not disturb the first one.
        w2, o2, i2 = build(state)
        for n in state["nodes"]:
            if n["category"] == "Resource":
                ow.close_world(i2[n["id"]], [o2.supports])
        with o2:
            ow.sync_reasoner_hermit(w2, debug=0)
        return {"UnderUsedResource": ids(o2.UnderUsedResource.instances())}

    h = step("HermiT", hermit)
    step("Pellet + SWRL", pellet)
    s = step("SPARQL loops", sparql)
    c = step("close_world", closed)
    loops = rank_loops(state, s["loops"]) if s else []
    cen = step("Centrality", lambda: centrality(state))
    idx = step("Index", lambda: index(state, loops))
    return {"steps": steps, "loops": loops, "somatic": (h or {}).get("SomaticSymptom", []),
            "under_used": (c or {}).get("UnderUsedResource", []), "central": cen, "index": idx}


def _weight(l: dict) -> float:
    return l["strength"] * STATUS_WEIGHT[l["status"]]


def rank_loops(state: dict, loops: list[list[str]]) -> list[dict]:
    """Strongest loop first. A loop is only as strong as its average link."""
    best: dict[tuple, float] = {}
    for l in state["links"]:
        if l["relation"] in ("maintains", "triggers"):
            k = (l["source_id"], l["target_id"])
            best[k] = max(best.get(k, 0), _weight(l))
    out = []
    for p in loops:
        w = [best[p[i], p[(i + 1) % len(p)]] for i in range(len(p))]
        out.append({"nodes": p, "strength": round(sum(w) / len(w), 3)})
    return sorted(out, key=lambda x: (-x["strength"], -len(x["nodes"]), x["nodes"]))


def centrality(state: dict) -> dict:
    g = nx.DiGraph()
    g.add_nodes_from(n["id"] for n in state["nodes"] if n["category"] != "LifeEvent")
    g.add_edges_from((l["source_id"], l["target_id"]) for l in state["links"]
                     if l["source_id"] in g and l["target_id"] in g)
    deg, bet = nx.degree_centrality(g), nx.betweenness_centrality(g)
    score = {n: round((deg[n] + bet[n]) / 2, 4) for n in g}
    top = max(sorted(score), key=score.get)
    return {"node": top, "neighbours": len(set(nx.all_neighbors(g, top))), "scores": score}


def index(state: dict, loops: list[dict]) -> dict:
    """Experimental index, 0 to 100. Not a clinical measure.

    load    = total weight of the links that sit on at least one loop
    support = total weight of supports + protectsAgainst links
    index   = 100 * load / (load + support + 4)
    weight  = link strength (1-3) x how sure we are (fact 1.0 ... uncertain 0.2)
    """
    on = {(p[i], p[(i + 1) % len(p)]) for x in loops for p in [x["nodes"]] for i in range(len(p))}
    load = sum(_weight(l) for l in state["links"]
               if l["relation"] in ("maintains", "triggers") and (l["source_id"], l["target_id"]) in on)
    support = sum(_weight(l) for l in state["links"] if l["relation"] in ("supports", "protectsAgainst"))
    return {"value": round(100 * load / (load + support + 4)), "load": round(load, 2), "support": round(support, 2)}
