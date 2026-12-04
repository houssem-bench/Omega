"""Export one participant's graph, the shared schema, the shared rules and the BFO bridge as single OWL files
that open in Protégé or WebProtégé.

Run:  python scripts/export_protege.py [session]      (default: the latest session available)
Writes export/protege/project1984_<session>_asserted.owl  (to reason on, in Protégé with Pellet)
   and export/protege/project1984_<session>_inferred.owl  (everything concluded + BFO alignment, to browse)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import owlready2 as ow  # noqa: E402
import rdflib  # noqa: E402
from rdflib.namespace import OWL, RDF, RDFS  # noqa: E402

from backend import config, pipeline, reason  # noqa: E402
from backend.onto import bfo  # noqa: E402

OUT = ROOT / "export" / "protege"
PID = pipeline.PARTICIPANT


def as_graph(*ontologies) -> rdflib.Graph:
    g = rdflib.Graph()
    for o in ontologies:
        tmp = OUT / "_tmp.nt"
        o.save(file=str(tmp), format="ntriples")
        g.parse(tmp, format="nt")
        tmp.unlink()
    return g


def finish(g: rdflib.Graph, iri: str, comment: str, path: Path):
    for s in list(g.subjects(RDF.type, OWL.Ontology)):   # one ontology header, no imports to resolve
        for t in list(g.triples((s, None, None))):
            g.remove(t)
    g.remove((None, OWL.imports, None))
    root = rdflib.URIRef(iri)
    g.add((root, RDF.type, OWL.Ontology))
    g.add((root, RDFS.comment, rdflib.Literal(comment, lang="en")))
    g.serialize(path, format="xml")
    print(f"  {path.relative_to(ROOT)}  ({len(g)} triples)")


def main(session: str):
    OUT.mkdir(parents=True, exist_ok=True)
    snap = pipeline.load(PID, session)
    if snap is None:
        sys.exit(f"No snapshot for {session}. Run: make precompute")
    state = snap["graph"]
    print(f"Participant {PID}, {session}")

    # BFO 2020 + IAO/MF/MFOEM/OGMS modules + the bridge (shared by both files)
    bw, _, bridge = bfo.build()
    imports = rdflib.Graph()
    for f in bfo.IMPORT_FILES:
        imports.parse(bfo.IMPORTS / f, format="xml")
    imports += as_graph(bridge)

    # 1) asserted: the schema, the shared SWRL rules, what pass 2 extracted, and its statements
    world, shared, personal, ind = reason.build(state, PID)
    asserted_statements = [s for s in state["statements"]]
    reason.write_statements(shared, personal, ind, asserted_statements)
    with shared:
        for r in reason.load_rules():
            ow.Imp().set_as_rule(r["swrl"])
    g = as_graph(shared, personal)   # no BFO here: Pellet with BFO + MFOEM takes minutes
    finish(g, f"http://example.org/project1984/{PID}/{session}/asserted",
           "Project 1984: shared schema + shared SWRL rules + one fictional participant's asserted statements. "
           "Open in Protégé and run Pellet (the rules use SWRL built-ins: HermiT cannot run them). "
           "The BFO alignment is in the inferred file.",
           OUT / f"project1984_{session}_asserted.owl")

    # 2) inferred: the saved world after HermiT + Pellet, with reasoner statements (for WebProtégé, no reasoner)
    db = config.RUNTIME / PID / f"{session}.sqlite3"
    w2 = ow.World(filename=str(db))
    onts = [o for o in w2.ontologies.values() if "project1984" in o.base_iri]
    g2 = as_graph(*onts) + imports
    w2.close()
    finish(g2, f"http://example.org/project1984/{PID}/{session}/inferred",
           "Same as the asserted file, with everything the reasoners and rules concluded written in, "
           "each conclusion as a Statement stated by the reasoner with its rule id and derivedFrom links. "
           "For tools without a reasoner, such as WebProtégé.",
           OUT / f"project1984_{session}_inferred.owl")


if __name__ == "__main__":
    avail = pipeline.available(PID)
    main(sys.argv[1] if len(sys.argv) > 1 else avail[-1])
