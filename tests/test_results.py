import csv
import io

from fastapi.testclient import TestClient

from backend import pipeline, review
from backend.main import app

BASE = "/participants/participant_01"


def web():
    return TestClient(app, raise_server_exceptions=False)


def notes(client, doc="notes_intake"):
    return client.get(f"{BASE}/documents/{doc}").json()["statements"]


def test_results_separate_bulk_from_single_accepts(demo):
    client = web()
    live = [s for s in notes(client) if s["inUse"]]
    review.decide(pipeline.PARTICIPANT, live[0]["key"], "accept")
    client.post(f"{BASE}/reviews/accept", json={"keys": [live[1]["key"], live[2]["key"]]})
    review.decide(pipeline.PARTICIPANT, live[3]["key"], "reject", "=not said")
    out = client.get(f"{BASE}/reviews/summary").json()
    total = out["total"]
    assert (total["accepted"], total["bulk"], total["rejected"], total["corrected"]) == (1, 2, 1, 0)
    assert total["pending"] == total["statements"] - 4 and out["sample"] is True
    for group in (out["by_document"], out["by_certainty"]):
        assert sum(r["statements"] for r in group) == total["statements"]

    file = client.get(f"{BASE}/reviews/export")
    assert file.status_code == 200 and "attachment" in file.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(file.text.lstrip("\ufeff"))))
    assert len(rows) == total["statements"]
    rejected = next(r for r in rows if r["decision"] == "rejected")
    assert rejected["reason"] == "'=not said"      # a spreadsheet must not run it as a formula
    assert sorted(r["decision"] for r in rows if r["decision"]) == ["accepted", "accepted in bulk",
                                                                    "accepted in bulk", "rejected"]


def current_index(client):
    return client.get(f"{BASE}").json()


def test_preview_shows_the_effect_and_saves_nothing(demo):
    client = web()
    cause = next(s for s in notes(client, "session_02") if s["predicate"] == "causes" and s["inUse"]
                 and (s["subject"], s["object"]) == ("anxiety", "poor_sleep"))
    out = client.post(f"{BASE}/reviews/preview", json={"key": cause["key"], "verdict": "reject"})
    assert out.status_code == 200, out.text
    out = out.json()
    assert any(r["predicate"] == "causes" and r["subject"] == "Anxiety" for r in out["removed"])
    assert out["loops_broken"] and len(out["index"]) == 2
    assert review.load(pipeline.PARTICIPANT) == {}


def missed_fact(client, **change):
    doc = client.get(f"{BASE}/documents/notes_intake").json()
    known = {(s["subject"], s["predicate"], s["object"]) for s in doc["statements"]}
    items = [e["id"] for e in doc["entities"] if e["kind"] == "Item"]
    subject, obj = next((a, b) for a in items for b in items if a != b and (a, "causes", b) not in known
                        and not any(s["subject"] == a and s["object"] == b for s in doc["statements"]))
    quote = next(s["quote_fr"] for s in doc["statements"] if s["verified"])
    return {"document": "notes_intake", "subject": subject, "predicate": "causes", "object": obj,
            "status": "ClinicalHypothesis", "quote": quote} | change


def test_a_missed_fact_can_be_added_and_removed(demo):
    client = web()
    fact = missed_fact(client)
    count = lambda: next(d for d in client.get(f"{BASE}/documents").json() if d["id"] == "notes_intake")["statements"]
    before = count()
    done = client.post(f"{BASE}/facts", json=fact)
    assert done.status_code == 200, done.text
    new = next(s for s in notes(client) if s["review"] == "add")
    assert new["inUse"] and (new["subject"], new["object"]) == (fact["subject"], fact["object"])
    later = client.get(f"{BASE}/documents/session_02").json()      # still there after the next session
    assert client.get(f"{BASE}/graph").status_code == 200 and later["statements"]
    assert count() == before                                         # it is not something Claude extracted
    assert client.get(f"{BASE}/reviews/summary").json()["added"] == 1
    assert client.post(f"{BASE}/facts", json=fact).status_code == 400   # already there
    review.decide(pipeline.PARTICIPANT, new["key"], "undo")
    assert review.load(pipeline.PARTICIPANT) == {} and not [s for s in notes(client) if s["review"] == "add"]


def test_an_added_fact_needs_a_real_quote_and_must_fit(demo):
    client = web()
    for change, word in (({"quote": "jamais dit nulle part"}, "quote"), ({"object": "nobody"}, "unknown"),
                         ({"predicate": "type", "object": "Feeling"}, "cannot")):
        r = client.post(f"{BASE}/facts", json=missed_fact(client, **change))
        assert r.status_code == 400 and word in r.json()["detail"].lower(), (change, r.text)
    assert review.load(pipeline.PARTICIPANT) == {}
