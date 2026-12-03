# Reference smoke test for rules/shared_rules.yaml (inline mini-schema). Verified: Owlready2 0.49, Java 21.
# The real schema lives in backend/onto/; keep this file only as a check that the rules still behave.
from owlready2 import *
import warnings; warnings.filterwarnings("ignore")
w = World(); o = w.get_ontology("http://example.org/project1984/shared#")
with o:
    # ---- upper layer
    class Participant(Thing): pass
    class Event(Thing): pass
    class Item(Thing): pass                       # anything on an axis
    class AgeBand(Thing): pass
    class Period(Thing): pass
    class Value(Thing): pass                      # value-list entries
    AllDisjoint([Participant, Event, Item, AgeBand, Period, Value])
    # ---- axis modules
    class SocialItem(Item): pass
    class MentalItem(Item): pass
    class PhysicalItem(Item): pass
    for n,p in [("SocialImpact",SocialItem),("Relationship",SocialItem),("SocialContext",SocialItem),
                ("Feeling",MentalItem),("Thought",MentalItem),("Belief",MentalItem),("CopingStrategy",MentalItem),
                ("BodyState",PhysicalItem),("BodySymptom",PhysicalItem),("MedicalCondition",PhysicalItem),("HealthBehaviour",PhysicalItem)]:
        type(n,(p,),{"namespace":o})
    # ---- relations
    class ledTo(Event >> Item): pass
    class causesIndirectly(Item >> Item, TransitiveProperty): pass
    class causes(causesIndirectly): pass
    class eases(Item >> Item): pass
    class before(Event >> Event, TransitiveProperty): pass
    class after(Event >> Event): inverse_property = before
    class bandBefore(AgeBand >> AgeBand, TransitiveProperty): pass
    class inAgeBand(ObjectProperty, FunctionalProperty): range=[AgeBand]
    class inPeriod(ObjectProperty, FunctionalProperty): range=[Period]
    class ageAtEvent(Event >> int, FunctionalProperty): pass
    class intensity(ObjectProperty, FunctionalProperty): range=[Value]
    class frequency(ObjectProperty, FunctionalProperty): range=[Value]
    class polarity(ObjectProperty, FunctionalProperty): range=[Value]
    class inMutualLoop(Item >> Item, SymmetricProperty): pass
    class InLoop(Item): pass
    class crossAxisLink(Item >> Item): pass
    class childhoodRootOf(Item >> Item): pass
    class relevantToLoop(Item >> Item): pass
    bands=[AgeBand(n) for n in ["band_5_9","band_10_14","band_15_19","band_20_24","band_25_plus"]]
    for a,b in zip(bands,bands[1:]): a.bandBefore=[b]
    childhood, adolescence, adulthood = Period("childhood"), Period("adolescence"), Period("adulthood")
    mild, moderate, severe = Value("mild"), Value("moderate"), Value("severe")
    often = Value("often"); resource=Value("resource"); burden=Value("burden")
    AllDifferent([mild,moderate,severe]); AllDifferent([resource,burden])
    # ---- defined classes (HermiT-safe)
    class Resource(Item): equivalent_to=[Item & polarity.value(resource)]
    class HighBurden(Item): equivalent_to=[Item & (intensity.value(severe) | (intensity.value(moderate) & frequency.value(often)))]

RULES = {
 # age bands (Pellet: built-ins). No band under 5.
 "AB1":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 5), lessThan(?a, 10) -> inAgeBand(?e, band_5_9)",
 "AB2":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 10), lessThan(?a, 15) -> inAgeBand(?e, band_10_14)",
 "AB3":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 15), lessThan(?a, 20) -> inAgeBand(?e, band_15_19)",
 "AB4":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 20), lessThan(?a, 25) -> inAgeBand(?e, band_20_24)",
 "AB5":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 25) -> inAgeBand(?e, band_25_plus)",
 # periods
 "PE1":"Event(?e), ageAtEvent(?e, ?a), lessThan(?a, 15) -> inPeriod(?e, childhood)",
 "PE2":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 15), lessThan(?a, 20) -> inPeriod(?e, adolescence)",
 "PE3":"Event(?e), ageAtEvent(?e, ?a), greaterThanOrEqual(?a, 20) -> inPeriod(?e, adulthood)",
 # inheritance: everything an event led to takes its band and period
 "IN1":"ledTo(?e, ?x), inAgeBand(?e, ?b) -> inAgeBand(?x, ?b)",
 "IN2":"ledTo(?e, ?x), inPeriod(?e, ?p) -> inPeriod(?x, ?p)",
 # order between events from bands
 "TE1":"Event(?x), Event(?y), inAgeBand(?x, ?b1), inAgeBand(?y, ?b2), bandBefore(?b1, ?b2) -> before(?x, ?y)",
 "TE2":"Event(?x), Event(?y), ageAtEvent(?x, ?a), ageAtEvent(?y, ?b), lessThan(?a, ?b) -> before(?x, ?y)",
 # loops
 "LO1":"causes(?a, ?b), causes(?b, ?a) -> inMutualLoop(?a, ?b)",
 "LO2":"Item(?a), causesIndirectly(?a, ?a) -> InLoop(?a)",
 "LO3":"Resource(?r), eases(?r, ?a), causesIndirectly(?a, ?a) -> relevantToLoop(?r, ?a)",
 "LO4":"Item(?x), inPeriod(?x, childhood), causes(?x, ?y), causesIndirectly(?y, ?y) -> childhoodRootOf(?x, ?y)",
 # cross-axis: direct causes only
 "XA1":"SocialItem(?a), MentalItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
 "XA2":"SocialItem(?a), PhysicalItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
 "XA3":"MentalItem(?a), SocialItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
 "XA4":"MentalItem(?a), PhysicalItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
 "XA5":"PhysicalItem(?a), SocialItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
 "XA6":"PhysicalItem(?a), MentalItem(?b), causes(?a, ?b) -> crossAxisLink(?a, ?b)",
}
with o:
    sep = Event("parents_separation", ageAtEvent=7)
    toddler = Event("hospital_stay", ageAtEvent=3)
    move = Event("moved_house", ageAtEvent=9)
    job = Event("job_loss", ageAtEvent=34)
    fam = o.SocialImpact("family_change"); rel = o.Relationship("relationship_with_father")
    fear = o.Feeling("fear_of_abandonment", intensity=severe)
    anx = o.Feeling("anxiety", intensity=moderate, frequency=often)
    sleep = o.BodyState("sleep")
    sport = o.HealthBehaviour("running", polarity=resource)
    sep.ledTo=[fam, fear]; fam.causes=[rel]; fear.causes=[anx]; anx.causes=[sleep]
    sleep.causes=[anx]          # added: makes a loop
    sport.eases=[sleep]         # added: a resource
with o: sync_reasoner(w, debug=0)                     # HermiT first, no rules yet
print("HermiT: consistent | Resource:", [x.name for x in o.Resource.instances()], "| HighBurden:", sorted(x.name for x in o.HighBurden.instances()))
with o:
    for r in RULES.values(): Imp().set_as_rule(r)
    sync_reasoner_pellet(w, infer_property_values=True, infer_data_property_values=True, debug=0)
nm=lambda v: v.name if v else "-"
for e in [toddler, sep, move, job]: print(f"{e.name:<20} band={nm(e.inAgeBand):<12} period={nm(e.inPeriod):<11} before={sorted(x.name for x in e.before)}")
for x in [fam, fear, rel, anx]: print(f"{x.name:<26} band={nm(x.inAgeBand):<10} period={nm(x.inPeriod)}")
print("mutual loop:", nm(anx), "<->", [x.name for x in anx.inMutualLoop])
print("InLoop:", sorted(x.name for x in o.InLoop.instances()))
print("relevantToLoop:", {sport.name:[x.name for x in sport.relevantToLoop]})
print("childhoodRootOf:", {fear.name:[x.name for x in fear.childhoodRootOf]})
print("crossAxis:", {x.name:[y.name for y in x.crossAxisLink] for x in o.Item.instances() if x.crossAxisLink})
