import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import concepts, config, pipeline
from backend.main import app

BASE = "/participants/participant_01"
QUOTE = "Plus je dors mal, plus je vérifie, et plus je vérifie, moins je dors"
ONTO = Path(concepts.__file__).parent / "onto"


def schema_files():
    return {f: hashlib.sha1(f.read_bytes()).hexdigest() for f in sorted(ONTO.rglob("*"))
            if f.suffix in (".owl", ".ttl", ".py", ".json", ".yaml")}


def test_candidates_match_by_spelling_in_several_languages():
    assert concepts.candidates("sleep problems")[0]["id"] == "BodyState"
    found = concepts.candidates("panique")
    assert found[0]["id"] == "MFOEM_000164" and found[0]["score"] == 100
    assert len({c["id"] for c in found}) == len(found) == 3


def test_queue_map_child_reject_and_export(demo):
    client = TestClient(app)
    before = schema_files()
    bad = client.post(f"{BASE}/concepts", json={"term": "sleep", "quote": "never said", "document": "notes_intake"})
    assert bad.status_code == 400
    out = client.post(f"{BASE}/concepts", json={"term": "sleep problems", "quote": QUOTE, "document": "notes_intake"}).json()
    again = client.post(f"{BASE}/concepts", json={"term": "Sleep problems", "quote": QUOTE, "document": "notes_intake"}).json()
    assert len(out["concepts"]) == len(again["concepts"]) == 1 and out["counts"]["pending"] == 1
    cid = out["concepts"][0]["id"]
    assert client.post(f"{BASE}/concepts/{cid}", json={"verdict": "child", "target": "intensity=mild"}).status_code == 400
    assert client.post(f"{BASE}/concepts/{cid}", json={"verdict": "map", "target": "Nope"}).status_code == 400
    assert client.post(f"{BASE}/concepts/nope", json={"verdict": "reject"}).status_code == 404
    done = client.post(f"{BASE}/concepts/{cid}", json={"verdict": "child", "target": "BodyState"}).json()
    assert done["counts"] == {"pending": 0, "map": 0, "child": 1, "reject": 0}
    rows = client.get(f"{BASE}/concepts/export").text.lstrip("﻿").splitlines()
    assert rows[0].startswith("term,parent_id") and rows[1].startswith("sleep problems,BodyState,BodyState,schema")
    assert client.get(f"{BASE}/dashboard").json()["concepts"]["child"] == 1
    assert schema_files() == before  # a proposed class never reaches the schema


def test_damaged_concepts_are_reported():
    config.REVIEWS.mkdir(parents=True)
    (config.REVIEWS / "participant_01_concepts.json").write_text('{"x": {"verdict": "maybe"}}', encoding="utf-8")
    with pytest.raises(pipeline.PipelineError):
        concepts.load("participant_01")
