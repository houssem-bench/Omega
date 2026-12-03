"""Reason over one version of a personal graph. The rules live in rules/shared_rules.yaml.

Order: direct triples -> SHACL -> HermiT (no rules yet) -> rules + Pellet -> a statement for
every inferred triple -> SPARQL loops -> close_world -> centrality -> SHACL again -> index.
"""
from __future__ import annotations

import io
import os
import re
import threading
import time
from pathlib import Path

import networkx as nx
import owlready2 as ow
import pyshacl
import rdflib
import yaml
from rdflib.namespace import RDF, RDFS, SH

from backend import config
from backend.onto import shared as sh
from backend.onto import statements as st
from backend.onto.shared.values import STATUS_WEIGHT, VALUES, stronger, weakest

if os.environ.get("JAVA_EXE"):
    ow.JAVA_EXE = os.environ["JAVA_EXE"]

LOCK = threading.Lock()  # one reasoning run at a time
S = rdflib.Namespace(sh.IRI)
P = rdflib.Namespace("http://example.org/project1984/personal#")  # only for matching rule bodies
BUILTINS = {"lessThan": "<", "lessThanOrEqual": "<=", "greaterThan": ">", "greaterThanOrEqual": ">=",
            "equal": "=", "notEqual": "!="}
OWL_RULES = {  # inferences that come from the schema itself, not from a SWRL rule
    "OWL-Resource": "Resource = Item with polarity resource",
    "OWL-HighBurden": "HighBurden = Item that is severe, or moderate and often",
    "OWL-causesIndirectly": "causes is a sub-property of the transitive causesIndirectly",
    "OWL-before": "before is transitive",
    "OWL-after": "after is the inverse of before",
}


# --- Rules ---------------------------------------------------------------
def load_rules() -> list[dict]:
    data = yaml.safe_load((config.ROOT / "rules/shared_rules.yaml").read_text(encoding="utf-8"))
    return [{**r, "family": family} for family, rules in data.items() for r in rules]


def atoms(text: str) -> list[tuple[str, list[str]]]:
    return [(n, [a.strip() for a in args.split(",")]) for n, args in re.findall(r"(\w+)\(([^)]*)\)", text)]


def body_query(swrl: str) -> tuple[str, list[str]]:
    """The body of a SWRL rule, written as a SPARQL query."""
    body, parts, names = swrl.split("->")[0], [], []
    term = lambda a: a if a.startswith("?") or re.fullmatch(r"-?\d+", a) else f":{a}"
    for name, args in atoms(body):
        names += [a for a in args if a.startswith("?") and a not in names]
        if name in BUILTINS:
            parts.append(f"FILTER({term(args[0])} {BUILTINS[name]} {term(args[1])})")
        elif len(args) == 1:
            parts.append(f"{args[0]} rdf:type/rdfs:subClassOf* :{name} .")
        else:
            parts.append(f"{term(args[0])} :{name} {term(args[1])} .")
    return f"SELECT DISTINCT {' '.join(names)} WHERE {{ {' '.join(parts)} }}", [n[1:] for n in names]


# --- Owlready2 worlds ------------------------------------------------------
def build(state: dict, pid: str):
    """A fresh world: the shared schema plus this person's direct triples."""
    world = ow.World()
    shared = sh.load(world)
    personal = world.get_ontology(f"http://example.org/project1984/{pid}#")
    personal.imported_ontologies.append(shared)
    ind: dict = {}
    with personal:
        for e in [*st.events(state), *st.items(state)]:
            first, *rest = [shared[t] for t in st.types(state, e)]
            ind[e] = first(e, namespace=personal)
            ind[e].is_a.extend(rest)
            ind[e].label = [state["entities"][e]["label"]]
        for s, p, o in st.facts(state):
            if s not in ind or p == "type":
                continue
            if p in sh.RELATIONS:
                if o in ind:
                    getattr(ind[s], p).append(ind[o])
            elif p == "ageAtEvent":
                ind[s].ageAtEvent = int(o)
            else:
                setattr(ind[s], p, shared[o])
        shared.Participant(pid, namespace=personal)
        if len(ind) > 1:
            ow.AllDifferent(list(ind.values()))
    return world, shared, personal, ind


def triples(world, shared, ind) -> set[tuple]:
    """Every (subject, predicate, object) about this person, as short names."""
    name = {x.storid: e for e, x in ind.items()}
    name |= {x.storid: x.name for c in (shared.AgeBand, shared.Period) for x in c.instances()}
    out = {(e, "type", c.name) for e, x in ind.items() for c in x.is_a
           if isinstance(c, ow.ThingClass) and c.namespace is shared}
    for p in [*sh.RELATIONS, *sh.INFERRED]:
        for s, _, o in world._get_obj_triples_spo_spo(None, shared[p].storid, None):
            if s in name and o in name:
                out.add((name[s], p, name[o]))
    return out


def write_statements(shared, personal, ind, statements: list[dict]) -> None:
    """Put the statements themselves into the ontology."""
    made = {}
    with personal:
        for s in statements:
            x = made[s["id"]] = shared.Statement(s["id"], namespace=personal)
            if s["subject"] in ind:
                x.statementSubject = [ind[s["subject"]]]
            x.statementPredicate = [s["predicate"]]
            target = ind.get(s["object"]) or (shared[s["object"]] if s["predicate"] != "type" else None)
            if target is not None:
                x.statementObject = [target]
            else:
                x.statementValue = [str(s["object"])]
            if s.get("statedBy"):
                x.statedBy = [shared[s["statedBy"]]]
            if s.get("status"):
                x.hasStatus = [shared[s["status"]]]
            if s.get("source"):
                x.hasSource = [shared.SourceDocument("doc_" + s["source"], namespace=personal)]
            x.inSession = [shared.Session("session_" + s["session"], namespace=personal)]
            for prop, key in (("quoteFr", "quote_fr"), ("quoteEn", "quote_en"), ("statementDate", "date"),
                              ("ruleId", "rule"), ("note", "note")):
                if s.get(key):
                    setattr(x, prop, [s[key]])
            if s["verified"] is not None:
                x.verified = [s["verified"]]
            x.inUse = [s["inUse"]]
        for s in statements:
            made[s["id"]].derivedFrom = [made[d] for d in s["derivedFrom"] if d in made]


def shacl(*ontologies) -> dict:
    g = rdflib.Graph()
    for o in ontologies:
        buf = io.BytesIO()
        o.save(file=buf, format="ntriples")
        g.parse(data=buf.getvalue().decode("utf-8"), format="nt")
    ok, report, _ = pyshacl.validate(g, shacl_graph=str(sh.SHAPES), shacl_graph_format="turtle", inference="none")
    bad = [{"node": str(report.value(r, SH.focusNode)).split("#")[-1], "message": str(report.value(r, SH.resultMessage))}
           for r in report.subjects(RDF.type, SH.ValidationResult)]
    count = lambda c: len(list(g.subjects(RDF.type, S[c])))
    return {"conforms": bool(ok), "violations": sorted(bad, key=lambda b: b["node"]), "statements_checked": count("Statement"),
            "shapes": ["Statement: exactly one statedBy, status and source", "Item: at least one axis class",
                       "ageAtEvent: one whole number, 0 or more"]}


# --- Statements for what was inferred ----------------------------------------
def _matching_graph(found: set[tuple], state: dict) -> rdflib.Graph:
    g = rdflib.Graph()
    for c, axis in sh.AXIS_OF.items():
        g.add((S[c], RDFS.subClassOf, S[axis]))
    for c in [*{*sh.AXIS_OF.values()}, *sh.INFERRED_CLASSES]:
        g.add((S[c], RDFS.subClassOf, S.Item))
    for i, b in enumerate(sh.BANDS):
        for later in sh.BANDS[i + 1:]:
            g.add((S[b], S.bandBefore, S[later]))
    for s, p, o in found | {k for k in st.facts(state) if k[1] != "type"}:
        if p == "type":
            g.add((P[s], RDF.type, S[o]))
        elif p == "ageAtEvent":
            g.add((P[s], S[p], rdflib.Literal(int(o))))
        else:
            g.add((P[s], S[p], S[o] if p in VALUES or o in sh.BANDS or o in sh.PERIODS else P[o]))
    return g


def _derivations(found: set[tuple], state: dict, rules: list[dict]) -> list[dict]:
    """Every way a rule or an axiom leads to a triple: {triple, rule, cap, needs, bindings}."""
    g, out = _matching_graph(found, state), []
    short = lambda t: str(t.toPython()).split("#")[-1]
    for r in rules:
        query, names = body_query(r["swrl"])
        head, args = atoms(r["swrl"].split("->")[1])[0]
        for row in g.query(query, initNs={"": S, "rdf": RDF, "rdfs": RDFS}):
            b = {n: short(v) for n, v in zip(names, row)}
            val = lambda a: b[a[1:]] if a.startswith("?") else a
            needs = [("class", val(x[0]), n) if len(x) == 1 else (val(x[0]), n, val(x[1]))
                     for n, x in atoms(r["swrl"].split("->")[0]) if n not in BUILTINS and n != "bandBefore"]
            triple = (val(args[0]), "type", head) if len(args) == 1 else (val(args[0]), head, val(args[1]))
            out.append({"triple": triple, "rule": r["id"], "cap": r["status_cap"], "needs": needs, "bindings": b})

    def axiom(rule, triple, *needs):
        out.append({"triple": triple, "rule": rule, "cap": "inherit", "needs": list(needs), "bindings": {}})

    causes = [t for t in found if t[1] == "causes"]
    indirect = [t for t in found if t[1] == "causesIndirectly"]
    before = [t for t in found if t[1] == "before"]
    for a, _, b in causes:
        axiom("OWL-causesIndirectly", (a, "causesIndirectly", b), (a, "causes", b))
        for x, _, y in indirect:
            if x == b:
                axiom("OWL-causesIndirectly", (a, "causesIndirectly", y), (a, "causes", b), (x, "causesIndirectly", y))
    for a, _, b in before:
        axiom("OWL-after", (b, "after", a), (a, "before", b))
        for x, _, y in before:
            if x == b:
                axiom("OWL-before", (a, "before", y), (a, "before", b), (x, "before", y))
    for e in st.items(state):
        axiom("OWL-Resource", (e, "type", "Resource"), (e, "polarity", "resource"))
        axiom("OWL-HighBurden", (e, "type", "HighBurden"), (e, "intensity", "severe"))
        axiom("OWL-HighBurden", (e, "type", "HighBurden"), (e, "intensity", "moderate"), (e, "frequency", "often"))
    return [d for d in out if d["triple"] in found]


def explain(state: dict, asserted: set[tuple], found: set[tuple], rules: list[dict]) -> tuple[list[dict], list[tuple]]:
    """One statement per inferred triple and rule. If a rule gives a triple in several ways,
    the strongest one counts. Returns (statements, triples nobody could explain)."""
    given = {k: s for k, s in st.facts(state).items()}
    new = found - asserted
    inferred: dict[tuple, dict] = {}
    by_triple: dict[tuple, list[tuple]] = {}

    def best(triple):
        """(status, where the statement is) of the strongest support for this triple."""
        options = [(given[triple]["status"], ("given", triple))] if triple in given else []
        options += [(inferred[k]["status"], ("inferred", k)) for k in by_triple.get(triple, [])]
        return min(options, key=lambda o: sh.STATUSES.index(o[0])) if options else None

    def support(need):
        if need[0] != "class":
            return best(need)
        _, e, c = need
        fits = lambda t: t == c or sh.AXIS_OF.get(t) == c or c == "Item" and t in sh.AXIS_OF
        options = [b for t in (*sh.CLASSES, "Event", *sh.INFERRED_CLASSES) if fits(t) and (b := best((e, "type", t)))]
        return min(options, key=lambda o: sh.STATUSES.index(o[0])) if options else None

    todo = [d for d in _derivations(found, state, rules) if d["triple"] in new]
    changed = True
    while changed:
        changed = False
        for d in todo:
            supports = [support(n) for n in d["needs"]]
            if None in supports:
                continue
            caps = [] if d["cap"] == "inherit" else [d["cap"]]
            status = weakest([s for s, _ in supports] + caps)
            k = (d["triple"], d["rule"])
            if k not in inferred or stronger(status, inferred[k]["status"]):
                inferred[k] = {**d, "status": status, "supports": [w for _, w in supports]}
                if k not in by_triple.setdefault(d["triple"], []):
                    by_triple[d["triple"]].append(k)
                changed = True

    order = sorted(inferred, key=lambda k: (k[1], k[0]))
    number = {k: f"in_{i:03d}" for i, k in enumerate(order, 1)}
    out = []
    for k in order:
        d = inferred[k]
        frm = [given[w]["id"] if where == "given" else number[w] for where, w in d["supports"]]
        out.append(_inferred(number[k], d["triple"], d["rule"], d["status"], list(dict.fromkeys(frm)), state["session"], d["bindings"]))
    lost = sorted(t for t in new if t not in by_triple)
    for i, t in enumerate(lost, len(order) + 1):
        out.append(_inferred(f"in_{i:03d}", t, "unexplained", "Uncertain", [], state["session"], {}))
    return out, lost


def _inferred(sid, triple, rule, status, derived_from, session, bindings) -> dict:
    s, p, o = triple
    return {"id": sid, "subject": s, "predicate": p, "object": o, "statedBy": "reasoner", "status": status,
            "source": "shared_rules", "session": session, "quote_fr": "", "quote_en": "", "date": "", "verified": None,
            "inUse": True, "note": "", "rule": rule, "derivedFrom": derived_from, "bindings": bindings}


# --- Loops, centrality, index --------------------------------------------------
PREFIX = f"PREFIX : <{sh.IRI}>\n"
ON_LOOP_QUERY = PREFIX + "SELECT DISTINCT ?x { ?x a ?c . ?c rdfs:subClassOf* :Item . ?x :causes ?y . ?y :causes* ?x . }"


def loop_query(n: int) -> str:
    v = [f"?n{i}" for i in range(n)]
    steps = " ".join(f"{v[i]} :causes {v[(i + 1) % n]} ." for i in range(n))
    pairs = " && ".join(f"{v[i]} != {v[j]}" for i in range(n) for j in range(i + 1, n))
    return f"{PREFIX}SELECT DISTINCT {' '.join(v)} {{ {steps} FILTER({pairs}) }}"


def item_loads(state: dict, inferred: list[dict]) -> dict[str, float]:
    """How heavy each item on a loop is."""
    burden = {s["subject"] for s in inferred if s["object"] == "HighBurden" and s["predicate"] == "type"}
    out = {}
    for s in inferred:
        if s["predicate"] == "type" and s["object"] == "InLoop":
            level = st.value(state, s["subject"], "intensity")
            points = VALUES["intensity"].index(level) + 1 if level else 1
            out[s["subject"]] = round(points * (1.5 if s["subject"] in burden else 1) * STATUS_WEIGHT[s["status"]], 3)
    return out


def index(state: dict, inferred: list[dict]) -> dict:
    """Experimental index, 0 to 100. Not a clinical measure.

    load   = for each item on a loop: intensity (1 to 3) x 1.5 if HighBurden x status weight
    relief = for each resource that eases such an item: how often it is used (1 to 4) x status weight
    index  = 100 x load / (load + relief + 4)
    A value that was not stated counts as 1.
    """
    loads = item_loads(state, inferred)
    resources = {s["subject"] for s in inferred if s["predicate"] == "type" and s["object"] == "Resource"}
    relief = 0.0
    for (s, p, o), statement in st.facts(state).items():
        if p == "eases" and s in resources and o in loads:
            f = st.value(state, s, "frequency")
            relief += (VALUES["frequency"].index(f) + 1 if f else 1) * STATUS_WEIGHT[statement["status"]]
    load = sum(loads.values())
    return {"value": round(100 * load / (load + relief + 4)), "load": round(load, 2), "relief": round(relief, 2), "items": loads}


def centrality(state: dict) -> dict | None:
    g = nx.DiGraph()
    g.add_edges_from((s, o) for s, p, o in st.facts(state) if p == "causes")
    if not g:
        return None
    deg, bet = nx.degree_centrality(g), nx.betweenness_centrality(g)
    score = {n: round((deg[n] + bet[n]) / 2, 4) for n in g}
    top = max(sorted(score), key=score.get)
    return {"item": top, "neighbours": len(set(nx.all_neighbors(g, top))), "scores": score}


# --- The whole run ----------------------------------------------------------------
def analyse(state: dict, pid: str, on_step=lambda name, info: None, sqlite: Path | None = None) -> dict:
    """Run every step. info is None when a step starts. A failing step is shown, never hidden."""
    with LOCK:
        return _analyse(state, pid, on_step, sqlite)


def _analyse(state: dict, pid: str, on_step, sqlite) -> dict:
    steps: list[dict] = []
    m: dict = {"inferred": [], "found": set(), "asserted": set()}
    rules = load_rules()

    def step(name, fn):
        on_step(name, None)
        t = time.perf_counter()
        try:
            out, ok = fn(), True
        except Exception as e:
            out, ok = {"error": f"{type(e).__name__}: {str(e)[:300]}"}, False
        info = {"name": name, "ok": ok, "ms": round((time.perf_counter() - t) * 1000), "result": out}
        steps.append(info)
        on_step(name, info)
        return out if ok else None

    def assert_triples():
        m["world"], m["shared"], m["personal"], m["ind"] = build(state, pid)
        m["asserted"] = m["found"] = triples(m["world"], m["shared"], m["ind"])
        return {"items": len(st.items(state)), "events": len(st.events(state)), "facts": len(st.facts(state)),
                "statements": len(state["statements"]), "unverified": sum(not s["verified"] for s in state["statements"])}

    def shacl_asserted():
        _, shared, personal, ind = build(state, pid)
        write_statements(shared, personal, ind, state["statements"])
        return shacl(shared, personal)

    def hermit():
        if list(m["world"].rules()):
            raise RuntimeError("Rules must not be loaded before HermiT")
        with m["personal"]:
            ow.sync_reasoner_hermit(m["world"], debug=0)
        bad = [c.name for c in m["world"].inconsistent_classes()]
        m["found"] = triples(m["world"], m["shared"], m["ind"])
        of = lambda c: sorted(s for s, p, o in m["found"] if p == "type" and o == c)
        return {"consistent": not bad, "inconsistent_classes": bad, "Resource": of("Resource"), "HighBurden": of("HighBurden")}

    def pellet():
        with m["shared"]:
            for r in rules:
                ow.Imp().set_as_rule(r["swrl"])
        with m["personal"]:
            ow.sync_reasoner_pellet(m["world"], infer_property_values=True, infer_data_property_values=True, debug=0)
        was = len(m["found"])
        m["found"] = triples(m["world"], m["shared"], m["ind"])
        return {"rules_loaded": len(rules), "new_triples": len(m["found"]) - was}

    def reasoner_statements():
        m["inferred"], lost = explain(state, m["asserted"], m["found"], rules)
        fired = []
        for r in [*rules, *({"id": k, "swrl": v, "family": "schema", "status_cap": "inherit"} for k, v in OWL_RULES.items())]:
            mine = [s for s in m["inferred"] if s["rule"] == r["id"]]
            fired.append({"id": r["id"], "family": r["family"], "swrl": r["swrl"], "cap": r["status_cap"], "count": len(mine),
                          "results": [{k: s[k] for k in ("id", "subject", "predicate", "object", "status", "derivedFrom", "bindings")} for s in mine]})
        return {"statements": len(m["inferred"]), "fired": fired, "unexplained": [list(t) for t in lost]}

    def sparql():
        raw = lambda q: [[v.name for v in r] for r in m["world"].sparql(q)]
        on_loop, loops, seen = sorted(r[0] for r in raw(ON_LOOP_QUERY)), [], set()
        for n in (2, 3, 4, 5):
            for row in raw(loop_query(n)):
                k = row.index(min(row))
                turned = tuple(row[k:] + row[:k])  # same loop, whichever item it starts at
                if turned not in seen:
                    seen.add(turned)
                    loops.append(list(turned))
        return {"items_on_a_loop": on_loop, "loops": loops, "queries": [ON_LOOP_QUERY, loop_query(3)]}

    def under_used():
        world, shared, personal, ind = build(state, pid)  # no rules here: HermiT only
        with personal:
            class UnderUsedResource(shared.Resource):
                equivalent_to = [shared.Resource & shared.eases.max(1, shared.Item)]
        for e in st.items(state):
            if st.value(state, e, "polarity") == "resource":
                ow.close_world(ind[e], [shared.eases])
        with personal:
            ow.sync_reasoner_hermit(world, debug=0)
        return {"UnderUsedResource": sorted(x.name for x in UnderUsedResource.instances())}

    def shacl_all():
        write_statements(m["shared"], m["personal"], m["ind"], state["statements"] + m["inferred"])
        return shacl(m["shared"], m["personal"])

    def save():
        sqlite.parent.mkdir(parents=True, exist_ok=True)
        tmp = sqlite.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        m["world"].set_backend(filename=str(tmp))
        m["world"].save()
        m["world"].close()
        tmp.replace(sqlite)
        return {"file": sqlite.name, "kb": round(sqlite.stat().st_size / 1024)}

    if step("Assert triples", assert_triples) is None:
        return {"steps": steps, "inferred": [], "loops": [], "under_used": [], "central": None, "index": None}
    step("SHACL: asserted", shacl_asserted)
    step("HermiT", hermit)
    step("Pellet + shared rules", pellet)
    step("Reasoner statements", reasoner_statements)
    s = step("SPARQL loops", sparql)
    c = step("close_world", under_used)
    cen = step("Centrality", lambda: centrality(state))
    step("SHACL: with inferred", shacl_all)
    idx = step("Index", lambda: index(state, m["inferred"]))
    if sqlite:
        step("Save SQLite", save)
    loads = item_loads(state, m["inferred"])
    loops = [{"nodes": p, "strength": round(sum(loads.get(e, 0) for e in p) / len(p), 3)} for p in (s or {"loops": []})["loops"]]
    loops.sort(key=lambda l: (-l["strength"], -len(l["nodes"]), l["nodes"]))
    return {"steps": steps, "inferred": m["inferred"], "loops": loops, "central": cen, "index": idx,
            "under_used": (c or {}).get("UnderUsedResource", [])}
