from fastapi.testclient import TestClient

from backend import documents, pipeline, reason, review
from backend.main import app


def test_quote_is_found_across_lines_and_guillemets():
    text = "Elle dit : « je ne dors\nplus » depuis mai."
    parts = documents.segments(text, {"s1": "je ne dors plus"})
    assert "".join(p["text"] for p in parts) == text
    assert [p["text"] for p in parts if p["ids"] == ["s1"]] == ["je ne dors\nplus"]


def test_overlapping_quotes_share_a_segment():
    parts = documents.segments("un deux trois", {"a": "un deux", "b": "deux trois"})
    assert next(p for p in parts if p["text"] == "deux")["ids"] == ["a", "b"]


def test_documents_api(demo):
    web = TestClient(app, raise_server_exceptions=False)
    base = "/participants/participant_01/documents"
    ids = [d["id"] for d in web.get(base).json()]
    assert ids[:2] == ["questionnaire", "notes_intake"]
    doc = web.get(f"{base}/notes_intake").json()
    shown = {i for p in doc["segments"] for i in p["ids"]}
    assert shown and shown | set(doc["unlocated"]) == {s["id"] for s in doc["statements"]}
    assert all(s["subject_label"] and s["key"] for s in doc["statements"])
    assert web.get(f"{base}/nope").status_code == 404


BASE = "/participants/participant_01"


def web():
    return TestClient(app, raise_server_exceptions=False)


def notes(client):
    return client.get(f"{BASE}/documents/notes_intake").json()["statements"]


def counts(client):
    return next(d for d in client.get(f"{BASE}/documents").json() if d["id"] == "notes_intake")


def test_riskiest_statements_come_first(demo):
    order = ["Uncertain", "ClinicalHypothesis", "ReasonableInference", "ReportedFact"]
    ranks = [-1 if s["verified"] is False else order.index(s["status"]) for s in notes(web())]
    assert ranks == sorted(ranks) and len(set(ranks)) > 1


def test_a_correction_does_not_add_to_the_count(demo):
    client = web()
    before = counts(client)
    s = next(s for s in notes(client) if s["predicate"] == "causes" and s["inUse"])
    status = "Uncertain" if s["status"] != "Uncertain" else "ReportedFact"
    review.decide(pipeline.PARTICIPANT, s["key"], "correct", change={"object": s["object"], "status": status})
    assert counts(client)["statements"] == before["statements"] and counts(client)["reviewed"] == 1


def test_bulk_accept_marks_several_without_reasoning(demo, monkeypatch):
    client = web()
    keys = [s["key"] for s in notes(client) if s["inUse"]][:3]
    monkeypatch.setattr(reason, "analyse", lambda *a, **k: 1 / 0)   # accepting changes no fact
    done = client.post(f"{BASE}/reviews/accept", json={"keys": keys + ["0" * 16]})
    assert done.status_code == 200 and done.json() == {"accepted": 3}
    assert [s["review"] for s in notes(client) if s["key"] in keys] == ["accept"] * 3
    assert client.post(f"{BASE}/reviews/accept", json={"keys": keys}).json() == {"accepted": 0}
