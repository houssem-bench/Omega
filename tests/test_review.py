import copy

import pytest
from fastapi.testclient import TestClient

from backend import config, pipeline, reason, review
from backend.main import app
from backend.onto import statements as st
from test_demo import fact, small


def pick(g, predicate, obj=None):
    return next(s for s in g["statements"] if s["predicate"] == predicate and obj in (None, s["object"]))


def no(g, s, why="wrong"):
    return {review.key_of(s): {"verdict": "reject", "reason": why, "change": None, "date": "2026-01-02"}}


def test_reject_keeps_the_statement_but_drops_the_fact():
    g = small("a type Feeling", "b type Feeling", "a causes b")
    out = review.apply(g, no(g, pick(g, "causes")))
    assert ("a", "causes", "b") not in st.facts(out) and ("a", "causes", "b") in st.facts(g)
    assert pick(out, "causes")["note"] == "Rejected by practitioner: wrong"
    assert len(out["statements"]) == len(g["statements"])


def test_accept_changes_nothing_but_the_mark():
    g = small("a type Feeling", "b type Feeling", fact("a causes b", status="ClinicalHypothesis"))
    d = {review.key_of(pick(g, "causes")): {"verdict": "accept", "reason": "", "change": None, "date": "x"}}
    s = pick(review.apply(g, d), "causes")
    assert s["review"] == "accept" and s["status"] == "ClinicalHypothesis" and s["inUse"]


def test_rejecting_the_only_class_removes_the_links():
    g = small("a type Feeling", "b type Feeling", "a causes b")
    out = review.apply(g, no(g, next(s for s in g["statements"] if s["subject"] == "b")))
    assert st.items(out) == ["a"] and not [k for k in st.facts(out) if k[1] == "causes"]


def test_rejecting_a_new_value_brings_the_old_one_back():
    old = small("a type Feeling", "a frequency often")
    new = st.update(old, dict(central_core="", entities=[], statements=[fact("a frequency rarely")], withdrawals=[]),
                    "session_02", {"notes_intake": "mot pour mot"}, "2026-02-01")
    out = review.apply(new, no(new, pick(new, "frequency", "rarely")))
    assert st.value(out, "a", "frequency") == "often"


def test_correction_is_a_new_practitioner_statement():
    g = small("a type Feeling", "a intensity mild")
    d = {review.key_of(pick(g, "intensity")): {"verdict": "correct", "reason": "", "date": "x",
                                            "change": {"object": "severe", "status": "ReportedFact"}}}
    out = review.apply(g, d)
    assert st.value(out, "a", "intensity") == "severe" and pick(out, "intensity", "severe")["statedBy"] == "practitioner"
    assert pick(out, "intensity", "mild")["note"] == "Corrected by practitioner"


def test_a_correction_outside_the_schema_is_refused():
    g = small("a type Feeling", "a intensity mild")
    d = {review.key_of(pick(g, "intensity")): {"verdict": "correct", "reason": "", "date": "x",
                                            "change": {"object": "huge", "status": "ReportedFact"}}}
    with pytest.raises(ValueError, match="huge"):
        review.apply(g, d, strict=next(iter(d)))
    assert st.value(review.apply(g, d), "a", "intensity") == "mild"


def test_a_decision_that_matches_nothing_is_ignored():
    g = small("a type Feeling")
    out = review.apply(g, {"0" * 16: {"verdict": "reject", "reason": "x", "change": None, "date": "x"}})
    assert st.items(out) == ["a"]


def causes_key(pid):
    g = review.apply(pipeline.load(pid, "session_02")["graph"], {})
    return next(s["key"] for s in g["statements"]
                if (s["subject"], s["predicate"], s["object"]) == ("anxiety", "causes", "poor_sleep"))


def test_rejection_reaches_loops_and_survives_a_reload(demo):
    pid = pipeline.PARTICIPANT
    before = review.effective(pid, "session_02")["analysis"]["loops"]
    review.decide(pid, causes_key(pid), "reject", "not said")
    after = review.effective(pid, "session_02")["analysis"]["loops"]
    assert len(after) < len(before) and review.load(pid)
    assert pipeline.load(pid, "session_02")["analysis"]["loops"] == before   # raw snapshot untouched
    review.decide(pid, causes_key(pid), "undo")
    assert review.effective(pid, "session_02")["analysis"]["loops"] == before


def test_failed_reasoning_keeps_no_decision(demo, monkeypatch):
    pid = pipeline.PARTICIPANT
    k = causes_key(pid)
    bad = {"steps": [{"name": "Pellet + shared rules", "ok": False, "ms": 0, "result": {}}],
           "inferred": [], "loops": [], "under_used": [], "central": None, "index": None}
    monkeypatch.setattr(reason, "analyse", lambda *a, **kw: copy.deepcopy(bad))
    with pytest.raises(pipeline.PipelineError, match="Pellet"):
        review.decide(pid, k, "reject", "x")
    assert review.load(pid) == {}


def test_damaged_reviews_file_is_reported():
    config.REVIEWS.mkdir(parents=True)
    (config.REVIEWS / "participant_01.json").write_text("{", encoding="utf-8")
    with pytest.raises(pipeline.PipelineError, match="damaged"):
        review.load("participant_01")


def test_review_endpoint(demo):
    web = TestClient(app, raise_server_exceptions=False)
    url = "/participants/participant_01/reviews"
    k = causes_key(pipeline.PARTICIPANT)
    assert web.post(url, json={"key": "0" * 16, "verdict": "accept"}).status_code == 404
    assert web.post(url, json={"key": k, "verdict": "reject"}).status_code == 400      # no reason
    assert web.post(url, json={"key": k, "verdict": "maybe"}).status_code == 422
    done = web.post(url, json={"key": k, "verdict": "reject", "reason": "not said"})
    assert done.status_code == 200 and "session_02" in done.json()["index"]


def correct(g, s, obj, status="ReportedFact"):
    return {review.key_of(s): {"verdict": "correct", "reason": "", "date": "x", "change": {"object": obj, "status": status}}}


def later(old, *raw):
    return st.update(old, dict(central_core="", entities=[], statements=list(raw), withdrawals=[]),
                     "session_02", {"notes_intake": "mot pour mot"}, "2026-02-01")


def in_use(g, predicate):
    return [s["object"] for s in st.used(g) if s["predicate"] == predicate]


def test_a_correction_that_no_longer_fits_is_skipped_and_marked():
    g = small("a type Feeling", "b type Feeling", "c type Feeling", "a causes b")
    d = correct(g, pick(g, "causes"), "c")
    g["statements"] = [s for s in g["statements"] if s["subject"] != "c"]      # a rebuild lost the target's class
    out = review.apply(g, d)
    assert ("a", "causes", "b") in st.facts(out) and pick(out, "causes")["stale"]
    with pytest.raises(ValueError):
        review.apply(g, d, strict=next(iter(d)))


def test_a_later_value_wins_over_an_earlier_correction():
    old = small("a type Feeling", "a frequency often")
    d = correct(old, pick(old, "frequency"), "rarely")
    out = review.apply(later(old, fact("a frequency sometimes")), d)
    assert in_use(out, "frequency") == ["sometimes"] and pick(out, "frequency", "often")["stale"]


def test_rejecting_a_replaced_value_does_not_bring_back_an_older_one():
    one = small("a type Feeling", "a frequency often")
    two = later(one, fact("a frequency rarely"))
    three = st.update(two, dict(central_core="", entities=[], statements=[fact("a frequency sometimes")], withdrawals=[]),
                      "session_03", {"notes_intake": "mot pour mot"}, "2026-03-01")
    out = review.apply(three, no(three, pick(three, "frequency", "rarely")))
    assert in_use(out, "frequency") == ["sometimes"]
    both = no(three, pick(three, "frequency", "rarely")) | no(three, pick(three, "frequency", "sometimes"))
    assert in_use(review.apply(three, both), "frequency") == ["often"]


def test_a_certainty_only_correction_can_be_undone(demo):
    pid = pipeline.PARTICIPANT
    k = causes_key(pid)
    review.decide(pid, k, "correct", change={"object": "poor_sleep", "status": "Uncertain"})
    review.decide(pid, k, "undo")
    assert review.load(pid) == {}


def test_broken_reasoning_still_serves_the_pages_and_allows_undo(demo, monkeypatch):
    pid = pipeline.PARTICIPANT
    k = causes_key(pid)
    other = next(s["key"] for s in review.apply(pipeline.load(pid, "session_02")["graph"], {})["statements"]
                 if s["key"] != k and s["predicate"] == "causes")
    review.decide(pid, k, "reject", "x")
    review.decide(pid, other, "accept")
    review._MEMO.clear()
    bad = {"steps": [{"name": "HermiT", "ok": False, "ms": 0, "result": {}}],
           "inferred": [], "loops": [], "under_used": [], "central": None, "index": None}
    monkeypatch.setattr(reason, "analyse", lambda *a, **kw: copy.deepcopy(bad))
    web = TestClient(app, raise_server_exceptions=False)
    base = "/participants/participant_01"
    for url in (base, f"{base}/graph", f"{base}/documents/notes_intake"):
        assert web.get(url).status_code == 200, url
    assert "HermiT" in web.get(base).json()["warning"]
    doc = web.get(f"{base}/documents/session_02").json()
    assert "HermiT" in doc["warning"]
    review.decide(pid, k, "undo")
    assert k not in review.load(pid)


def test_a_correction_to_an_item_that_lost_its_class_is_explained():
    g = small("a type Feeling", "b type Feeling", "c type Feeling", "a causes b")
    d = correct(g, pick(g, "causes"), "c")
    g["statements"] = [s for s in g["statements"] if s["subject"] != "c"]
    assert "no accepted class" in pick(review.apply(g, d), "causes")["stale"]


def test_a_badly_formed_decision_is_a_plain_error(demo):
    pid = pipeline.PARTICIPANT
    review.save(pid, {"abc": {"verdict": "reject"}})
    with pytest.raises(pipeline.PipelineError, match="damaged"):
        review.load(pid)
