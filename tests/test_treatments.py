from fastapi.testclient import TestClient

from backend import pipeline, review, treatments
from backend.main import app

BASE = "/participants/participant_01"


def loops_by_id(out):
    return {l["id"]: l for l in out["loops"]}


def test_chain_follows_inferences_down_to_quotes():
    by_id = {"st_1": {"id": "st_1", "statedBy": "participant", "subject": "a", "predicate": "causes", "object": "b",
                      "quote_fr": "q1", "derivedFrom": []},
             "in_1": {"id": "in_1", "statedBy": "reasoner", "derivedFrom": ["st_1", "in_2"]},
             "in_2": {"id": "in_2", "statedBy": "reasoner", "derivedFrom": ["in_1", "st_1"]}}  # a cycle
    out = treatments.chain(by_id, {"statedBy": "reasoner", "derivedFrom": ["in_1"]})
    assert [q["id"] for q in out] == ["st_1"] and out[0]["quote_fr"] == "q1"


def test_treatments_api_shows_loops_resources_and_reasons(demo):
    out = TestClient(app).get(f"{BASE}/treatments").json()
    loops = loops_by_id(out)
    mutual = loops["checking>poor_sleep"]
    assert {i["axes"][0] for i in mutual["items"]} == {"Mental", "Physical"}
    assert any(w["rule"] == "LO1" and w["sentence"] for w in mutual["why"])
    links = [k for l in out["loops"] for r in l["resources"] for k in r["links"]]
    assert any(k["rule"] == "LO3" for k in links) and any(k["predicate"] == "eases" for k in links)
    every = links + [w for l in out["loops"] for w in l["why"] + l["roots"]]
    assert all(k["quotes"] and all(q["quote_fr"] for q in k["quotes"]) for k in every)
    latest = pipeline.load(pipeline.PARTICIPANT, pipeline.available(pipeline.PARTICIPANT)[-1])
    assert [u["id"] for u in out["under_used"]] == latest["analysis"]["under_used"] and out["sample"] is True


def test_a_rejection_in_documents_reaches_treatments(demo):
    pid = pipeline.PARTICIPANT
    latest = pipeline.available(pid)[-1]
    g = review.apply(pipeline.load(pid, latest)["graph"], {})
    keys = [s["key"] for s in g["statements"] if s["inUse"] and review.reviewable(s)
            and (s["subject"], s["predicate"], s["object"]) == ("poor_sleep", "causes", "checking")]
    assert keys
    for k in keys:
        review.decide(pid, k, "reject", "not said")
    assert "checking>poor_sleep" not in loops_by_id(treatments.for_participant(pid))
    for k in keys:
        review.decide(pid, k, "undo")
    assert "checking>poor_sleep" in loops_by_id(treatments.for_participant(pid))
