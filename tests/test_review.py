import copy

import pytest

from backend import config, pipeline, reason, review
from backend.onto import statements as st
from test_demo import fact, small


def pick(g, predicate, obj=None):
    return next(s for s in g["statements"] if s["predicate"] == predicate and obj in (None, s["object"]))


def no(g, s, why="wrong"):
    return {review.key(s): {"verdict": "reject", "reason": why, "change": None, "date": "2026-01-02"}}


def test_reject_keeps_the_statement_but_drops_the_fact():
    g = small("a type Feeling", "b type Feeling", "a causes b")
    out = review.apply(g, no(g, pick(g, "causes")))
    assert ("a", "causes", "b") not in st.facts(out) and ("a", "causes", "b") in st.facts(g)
    assert pick(out, "causes")["note"] == "Rejected by practitioner: wrong"
    assert len(out["statements"]) == len(g["statements"])


def test_accept_changes_nothing_but_the_mark():
    g = small("a type Feeling", "b type Feeling", fact("a causes b", status="ClinicalHypothesis"))
    d = {review.key(pick(g, "causes")): {"verdict": "accept", "reason": "", "change": None, "date": "x"}}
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
    d = {review.key(pick(g, "intensity")): {"verdict": "correct", "reason": "", "date": "x",
                                            "change": {"object": "severe", "status": "ReportedFact"}}}
    out = review.apply(g, d)
    assert st.value(out, "a", "intensity") == "severe" and pick(out, "intensity", "severe")["statedBy"] == "practitioner"
    assert pick(out, "intensity", "mild")["note"] == "Corrected by practitioner"


def test_a_correction_outside_the_schema_is_refused():
    g = small("a type Feeling", "a intensity mild")
    d = {review.key(pick(g, "intensity")): {"verdict": "correct", "reason": "", "date": "x",
                                            "change": {"object": "huge", "status": "ReportedFact"}}}
    with pytest.raises(ValueError, match="huge"):
        review.apply(g, d)


def test_a_decision_that_matches_nothing_is_ignored():
    g = small("a type Feeling")
    out = review.apply(g, {"0" * 16: {"verdict": "reject", "reason": "x", "change": None, "date": "x"}})
    assert st.items(out) == ["a"]
