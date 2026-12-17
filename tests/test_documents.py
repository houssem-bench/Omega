from fastapi.testclient import TestClient

from backend import documents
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
