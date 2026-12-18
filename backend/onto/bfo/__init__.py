"""Alignment of the shared schema with BFO 2020 and with ontologies built on it (IAO, MF, MFOEM, OGMS).

This is a *bridge*: it says where each class of our schema sits in BFO. It is checked with HermiT
(`python scripts/check_bfo.py`, `tests/test_bfo.py`), but it is NOT loaded by the demo pipeline:
the demo reasons exactly as before. To change a mapping, edit only MAPPING below.

The files in imports/ are modules extracted with ROBOT (BOT method) from:
BFO 2020 (bfo-core.owl, ISO/IEC 21838-2), IAO, MF, MFOEM and OGMS (ogms-edit.owl).
"""
from __future__ import annotations

from pathlib import Path

import owlready2 as ow

from backend.onto import shared

OBO = "http://purl.obolibrary.org/obo/"
BRIDGE_IRI = "http://example.org/project1984/bfo-bridge#"
IMPORTS = Path(__file__).with_name("imports")
IMPORT_FILES = ["bfo-core.owl", "iao_import.owl", "mf_import.owl", "mfoem_import.owl", "ogms_import.owl"]

# class of our schema -> (target term, label of the target, why). None = deliberately not attached.
MAPPING: dict[str, tuple[str, str, str] | None] = {
    # upper layer
    "Participant": ("BFO_0000030", "object", "a person persists through time"),
    "Event": ("BFO_0000015", "process", "something that happens and unfolds in time"),
    "Session": ("BFO_0000015", "process", "a meeting that happens on a date"),
    "Statement": ("IAO_0000030", "information content entity", "what is said about a thing, not the thing"),
    "SourceDocument": ("IAO_0000310", "document", "questionnaire, notes"),
    "Item": None,          # mixes processes, dispositions and qualities: attached class by class
    "SocialItem": None,    # the axes are views that cut across BFO categories
    "MentalItem": None,
    "PhysicalItem": None,
    "AgeBand": None,       # TO DISCUSS: BFO temporal region or a plain value list
    "Period": None,        # same question as AgeBand
    "Value": None,         # value lists are categories, not things in the world
    # mental axis
    "Feeling": ("MFOEM_000006", "subjective affective feeling", "reuse MFOEM: in MFOEM a feeling is a process"),
    "Thought": ("MF_0000020", "mental process", "reuse MF"),
    "Belief": ("BFO_0000016", "disposition", "a lasting conviction that shows in thoughts and acts"),
    "CopingStrategy": ("BFO_0000016", "disposition", "a tendency realised in behaviour"),
    # physical axis
    "BodyState": ("BFO_0000019", "quality", "sleep quality, energy level"),
    "BodySymptom": ("OGMS_0000020", "symptom", "reuse OGMS"),
    "MedicalCondition": ("OGMS_0000031", "disease", "reuse OGMS; only when reported by a professional"),
    "HealthBehaviour": ("BFO_0000015", "process", "a habit is a series of acts"),
    # social axis
    "SocialImpact": ("BFO_0000015", "process", "a change in role or place among others"),
    "Relationship": ("BFO_0000145", "relational quality", "a bond that depends on two or more bearers"),
    "SocialContext": None,  # TO DISCUSS: a 'situation' has no single BFO category
}


def schema_classes() -> list[str]:
    """Every named class of the shared schema (built in a throw-away world)."""
    w = ow.World()
    o = shared.load(w)
    return sorted(c.name for c in o.classes()
                  if c.name not in shared.INFERRED_CLASSES)


def build(world: ow.World | None = None, extra_tests: bool = False):
    """Load BFO + modules + our schema + the bridge into one world. Returns (world, schema, bridge)."""
    world = world or ow.World()
    for f in IMPORT_FILES:
        world.get_ontology(f"file://{IMPORTS / f}").load()
    schema = shared.load(world)
    bridge = world.get_ontology(BRIDGE_IRI)
    with bridge:
        for name, target in MAPPING.items():
            if target is None:
                continue
            ours, theirs = schema[name], world[OBO + target[0]]
            if theirs is None:
                raise KeyError(f"{target[0]} ({target[1]}) is not in the imported modules")
            ours.is_a.append(theirs)
    return world, schema, bridge


def multi_axis_conflicts() -> list[tuple[str, str]]:
    """Pairs of classes from different axes that BFO forbids on one item (e.g. a process that is a quality)."""
    world, schema, bridge = build()
    leaves = {c: m.AXIS for m in shared.AXES for c in m.CLASSES}
    pairs, tests = [], {}
    names = sorted(leaves)
    with bridge:
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if leaves[a] == leaves[b] or MAPPING.get(a) is None or MAPPING.get(b) is None:
                    continue
                t = type(f"Test_{a}_and_{b}", (ow.Thing,), {"namespace": bridge})
                t.equivalent_to = [schema[a] & schema[b]]
                tests[t] = (a, b)
    ow.sync_reasoner_hermit(world, infer_property_values=False, debug=0)
    bad = set(world.inconsistent_classes())
    return sorted(pair for t, pair in tests.items() if t in bad)


def save_bridge(path: Path):
    world, _, bridge = build()
    bridge.save(file=str(path), format="rdfxml")
