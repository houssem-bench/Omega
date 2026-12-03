"""The shared schema: upper layer, three axis modules, statements, value lists.

`load(world)` writes it into an Owlready2 world. Every personal graph imports it.
"""
from __future__ import annotations

from pathlib import Path

import owlready2 as ow

from . import mental, physical, social
from .values import BANDS, PERIODS, STATED_BY, STATUSES, VALUES

IRI = "http://example.org/project1984/shared#"
SHAPES = Path(__file__).with_name("shapes.ttl")
AXES = [social, mental, physical]
AXIS_OF = {c: m.AXIS for m in AXES for c in m.CLASSES}          # class name -> axis class
CLASSES = {c: text for m in AXES for c, text in m.CLASSES.items()}
RELATIONS = {"ledTo": ("Event", "Item"), "causes": ("Item", "Item"), "eases": ("Item", "Item")}
# What rules and OWL axioms may add.
INFERRED = ["causesIndirectly", "before", "after", "inAgeBand", "inPeriod", "inMutualLoop",
            "crossAxisLink", "childhoodRootOf", "relevantToLoop"]
INFERRED_CLASSES = ["Resource", "HighBurden", "InLoop"]


def load(world: ow.World):
    o = world.get_ontology(IRI)
    with o:
        # --- Upper layer
        class Participant(ow.Thing): pass
        class Event(ow.Thing): pass
        class Item(ow.Thing): pass
        class Statement(ow.Thing): pass
        class AgeBand(ow.Thing): pass
        class Period(ow.Thing): pass
        class Session(ow.Thing): pass
        class SourceDocument(ow.Thing): pass
        class Value(ow.Thing): pass
        ow.AllDisjoint([Participant, Event, Item, AgeBand, Period, Value])

        # --- Axis modules. Classes of different axes may overlap: an item can sit on two.
        for m in AXES:
            axis = type(m.AXIS, (Item,), {"namespace": o})
            for c in m.CLASSES:
                type(c, (axis,), {"namespace": o})

        # --- Relations
        class ledTo(Event >> Item): pass
        class causesIndirectly(Item >> Item, ow.TransitiveProperty): pass
        class causes(causesIndirectly): pass
        class eases(Item >> Item): pass
        class before(Event >> Event, ow.TransitiveProperty): pass
        class after(Event >> Event): inverse_property = before
        class bandBefore(AgeBand >> AgeBand, ow.TransitiveProperty): pass
        class inAgeBand(ow.ObjectProperty, ow.FunctionalProperty): range = [AgeBand]
        class inPeriod(ow.ObjectProperty, ow.FunctionalProperty): range = [Period]
        class ageAtEvent(Event >> int, ow.FunctionalProperty): pass
        for p in VALUES:
            type(p, (ow.ObjectProperty, ow.FunctionalProperty), {"namespace": o, "range": [Value]})

        # --- What the rules write
        class inMutualLoop(Item >> Item, ow.SymmetricProperty): pass
        class InLoop(Item): pass
        class crossAxisLink(Item >> Item): pass
        class childhoodRootOf(Item >> Item): pass
        class relevantToLoop(Item >> Item): pass

        # --- Statements
        class statementSubject(Statement >> ow.Thing): pass
        class statementPredicate(Statement >> str): pass
        class statementObject(Statement >> ow.Thing): pass
        class statementValue(Statement >> str): pass
        class statedBy(Statement >> Value): pass
        class hasStatus(Statement >> Value): pass
        class hasSource(Statement >> SourceDocument): pass
        class inSession(Statement >> Session): pass
        class derivedFrom(Statement >> Statement): pass
        for p in ("quoteFr", "quoteEn", "statementDate", "ruleId", "note"):
            type(p, (ow.DataProperty,), {"namespace": o, "domain": [Statement], "range": [str]})
        for p in ("verified", "inUse"):
            type(p, (ow.DataProperty,), {"namespace": o, "domain": [Statement], "range": [bool]})

        # --- Value lists
        for names in [*VALUES.values(), STATED_BY, STATUSES]:
            ow.AllDifferent([Value(n) for n in names])
        bands = [AgeBand(n) for n in BANDS]
        for i, b in enumerate(bands):
            b.bandBefore = bands[i + 1:]  # every pair, so nothing is left for a reasoner to add here
        ow.AllDifferent(bands)
        ow.AllDifferent([Period(n) for n in PERIODS])

        # --- Defined classes, worked out by HermiT
        class Resource(Item):
            equivalent_to = [Item & o.polarity.value(o.resource)]
        class HighBurden(Item):
            equivalent_to = [Item & (o.intensity.value(o.severe)
                                     | (o.intensity.value(o.moderate) & o.frequency.value(o.often)))]
    return o
