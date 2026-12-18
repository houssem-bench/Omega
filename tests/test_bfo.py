"""The BFO bridge: every schema class is mapped or left open on purpose, and HermiT accepts it."""
import owlready2 as ow

from backend.onto import bfo, shared


def test_every_schema_class_is_in_the_mapping():
    missing = [c for c in bfo.schema_classes() if c not in bfo.MAPPING]
    assert not missing, f"add these to MAPPING (or map them to None): {missing}"


def test_bridge_is_consistent_with_hermit():
    world, schema, _ = bfo.build()
    ow.sync_reasoner_hermit(world, infer_property_values=False, debug=0)
    bad = [c for c in world.inconsistent_classes() if c.namespace.base_iri == schema.base_iri]
    assert not bad
    # spot checks: our classes now sit under BFO
    assert world[bfo.OBO + "BFO_0000015"] in schema.Event.ancestors()
    assert world[bfo.OBO + "BFO_0000030"] in schema.Participant.ancestors()
    assert world[bfo.OBO + "BFO_0000015"] in schema.Feeling.ancestors()  # MFOEM: a feeling is a process


def test_bfo_flags_impossible_cross_axis_items():
    conflicts = bfo.multi_axis_conflicts()
    assert ("BodyState", "Feeling") in conflicts      # a quality cannot be a process
    assert ("HealthBehaviour", "SocialContext") not in conflicts  # SocialContext is left open
    # the sample participant's only two-axis item (choir) is not a forbidden pair
    assert all(pair not in conflicts for pair in [("HealthBehaviour", "SocialContext")])
