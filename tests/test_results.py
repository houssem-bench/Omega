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
