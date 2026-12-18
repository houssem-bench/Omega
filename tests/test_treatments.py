from fastapi.testclient import TestClient

import pytest

from backend import config, pipeline, plan, review, treatments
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
    assert all(len({(q["source"], q["quote_fr"]) for q in k["quotes"]}) == len(k["quotes"]) for k in every)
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


def test_a_work_note_is_kept_apart_from_the_graph(demo):
    pid = pipeline.PARTICIPANT
    client = TestClient(app)
    before = review.effective(pid, pipeline.available(pid)[-1])["analysis"]
    r = client.put(f"{BASE}/treatments/notes", json={"loop": ["checking", "poor_sleep"], "text": " Sleep diary ", "status": "trying"})
    note = loops_by_id(r.json())["checking>poor_sleep"]["note"]
    assert (note["text"], note["status"]) == ("Sleep diary", "trying")
    assert review.effective(pid, pipeline.available(pid)[-1])["analysis"] == before and review.load(pid) == {}
    assert client.put(f"{BASE}/treatments/notes", json={"loop": ["checking"], "status": "best"}).status_code == 400
    plan.note(pid, ["gone", "loop"], "old idea", "idea")
    out = client.get(f"{BASE}/treatments").json()
    assert [o["loop"] for o in out["orphans"]] == [["gone", "loop"]]
    client.put(f"{BASE}/treatments/notes", json={"loop": ["checking", "poor_sleep"], "text": ""})
    assert list(plan.load(pid)) == ["gone>loop"]


def test_damaged_notes_are_reported():
    config.REVIEWS.mkdir(parents=True)
    (config.REVIEWS / "participant_01_plan.json").write_text("[", encoding="utf-8")
    with pytest.raises(pipeline.PipelineError):
        plan.load("participant_01")
