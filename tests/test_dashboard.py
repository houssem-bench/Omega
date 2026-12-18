from fastapi.testclient import TestClient

from backend import dashboard, pipeline, review
from backend.main import app
from backend.onto import bfo

BASE = "/participants/participant_01"


def rule(out, rid):
    return next(r for r in out["explainability"]["rules"] if r["rule"] == rid)


def test_dashboard_api_without_decisions(demo):
    out = TestClient(app).get(f"{BASE}/dashboard").json()
    p, x = out["participant"], out["explainability"]
    assert p["sessions"] == 3 and p["loops"] > 0 and sum(p["items_by_axis"].values()) >= p["items"]
    assert x["total"]["made"] > 0 and x["total"]["lose_support"] == 0 and x["total"]["kept"] == x["total"]["made"]
    assert x["total"]["fully_quoted"] == x["total"]["kept"]  # every sample quote is found in its document
    assert rule(out, "LO1")["kind"] == "SWRL" and rule(out, "LO1")["sentence"]
    assert any(r["kind"] == "OWL" and r["made"] for r in x["rules"])
    assert all(r["rate"] is None for r in out["review"]["kept_when_read"]) and out["sample"] is True
    assert out["concepts"] == {"pending": 0, "map": 0, "child": 0, "reject": 0}


def test_ontology_card_counts_bfo_coverage_and_finds_no_conflict(demo):
    snap = review.effective(pipeline.PARTICIPANT, pipeline.available(pipeline.PARTICIPANT)[-1])
    o = dashboard.ontology(snap)
    assert (o["mapped"], o["classes"]) == (sum(t is not None for t in bfo.MAPPING.values()), len(bfo.MAPPING))
    assert "SocialContext" in o["left_open"] and o["forbidden_pairs"] == 21 and o["conflicts"] == []
    dashboard.ontology(snap)
    assert dashboard.forbidden_pairs.cache_info().misses == 1  # HermiT ran once


def test_a_rejection_makes_inferences_lose_their_support(demo):
    pid = pipeline.PARTICIPANT
    g = review.apply(pipeline.load(pid, pipeline.available(pid)[-1])["graph"], {})
    keys = [s["key"] for s in g["statements"] if s["inUse"] and review.reviewable(s)
            and (s["subject"], s["predicate"], s["object"]) == ("poor_sleep", "causes", "checking")]
    for k in keys:
        review.decide(pid, k, "reject", "not said")
    out = dashboard.build(pid)
    assert rule(out, "LO1")["lose_support"] >= 1 and rule(out, "LO1")["kept"] < rule(out, "LO1")["made"]
    reported = next(r for r in out["review"]["kept_when_read"] if r["certainty"] == "ReportedFact")
    assert reported["rate"] == 0.0
    for k in keys:
        review.decide(pid, k, "undo")
    assert dashboard.build(pid)["explainability"]["total"]["lose_support"] == 0
