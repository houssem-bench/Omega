import copy
import json
import re
import subprocess
import sys

import owlready2 as ow
import pytest
from fastapi.testclient import TestClient

from backend import config, pipeline, reason, view
from backend.ingest import parser
from backend.llm import client, prompts
from backend.main import app
from backend.onto import shared as sh
from backend.onto import statements as st
from backend.onto.shared.values import weakest

DATA = config.DATA / "participant_01"
LOOP = {"poor_sleep", "fatigue", "anxiety", "checking"}


def result(snap, name):
    return next(t["result"] for t in snap["trace"] if t["name"] == name)


def inferred(snap, predicate, subject=None):
    return [s for s in snap["analysis"]["inferred"] if s["predicate"] == predicate and subject in (None, s["subject"])]


def loop_strength(snap, members=LOOP):
    return next(l["strength"] for l in snap["analysis"]["loops"] if set(l["nodes"]) == members)


def fact(text, status="ReportedFact", by="participant", quote="mot pour mot"):
    s, p, o = text.split()
    return dict(subject=s, predicate=p, object=o, statedBy=by, status=status, source="notes_intake", quote_fr=quote, quote_en="x")


def small(*raw, sources=None):
    raw = [fact(r) if isinstance(r, str) else r for r in raw]
    names = {r["subject"] for r in raw if r["predicate"] == "type"}
    return st.start(dict(central_core="", symptom_onset="", entities=[dict(id=n, label=n) for n in sorted(names)], statements=raw),
                    sources or {"notes_intake": "mot pour mot"}, "2026-01-01")


# --- PDF -------------------------------------------------------------------
def test_every_question_recovered():
    template = json.loads(parser.TEMPLATE.read_text(encoding="utf-8"))
    answers = json.loads((DATA / "src/answers.json").read_text(encoding="utf-8"))
    parsed = parser.parse_pdf(DATA / "questionnaire.pdf")
    questions = [(s["title"], q) for s in template["sections"] for q in s["questions"]]
    assert len(questions) == 44 and parsed["missing"] == []
    for title, q in questions:
        assert parsed["sections"][title][q["heading"]] == answers[q["id"]]


def test_pypdf_fallback(monkeypatch):
    import pdfplumber
    monkeypatch.setattr(pdfplumber, "open", lambda *a, **k: 1 / 0)
    assert parser.parse_pdf(DATA / "questionnaire.pdf")["missing"] == []


def test_wrong_pdf_is_refused():
    with pytest.raises(parser.ParseError):
        parser.parse_text("Une facture sans rapport")


# --- Prompts and cache keys ---------------------------------------------------
def test_host_prompts_sent_word_for_word():
    p1 = prompts.host("p1_initial")
    assert prompts.p1("Q", "N").startswith(p1[: p1.index(prompts.P1_SLOT_START)])
    for sent in (prompts.p1("Q", "N"), prompts.p3("C"), prompts.p4("C", "N"), prompts.p5("C", "N")):
        assert sent.endswith(prompts.ENGLISH) and "[ICI" not in sent


def test_pass2_version_changes_only_the_pass2_key():
    key = client.cache_key
    assert key("p", None, "m") == key("p", None, "m", "")
    assert key("p", {}, "m", "v1") != key("p", {}, "m", "v2")


def test_pass2_prompt_offers_the_whole_vocabulary():
    for word in [*sh.CLASSES, *sh.RELATIONS, *(v for vs in sh.VALUES.values() for v in vs)]:
        assert word in prompts.RULES


# --- Accepting and rejecting statements ------------------------------------------
def test_anything_outside_the_schema_is_rejected_and_logged():
    g = small("a type Feeling", "e type Event", "a type Diagnosis", "a intensity huge", "a causes e", "e causes a", "a ledTo e",
              "a ageAtEvent 7", "e ageAtEvent young", "a causes ghost", "a causes a", "e type Feeling",
              {**fact("a polarity burden"), "statedBy": "reasoner"}, {**fact("a polarity burden"), "confidence": 1})
    assert len(g["rejected"]) == 12 and all(r["reason"] for r in g["rejected"])
    assert len(g["statements"]) == 2


def test_fake_quote_is_flagged_kept_and_counts_as_uncertain():
    g = small("a type Feeling", "b type Feeling", fact("a causes b", quote="une phrase jamais dite"))
    s = next(s for s in g["statements"] if s["predicate"] == "causes")
    assert s["verified"] is False and s["inUse"] and s["status"] == "ReportedFact"
    assert st.facts(g)[("a", "causes", "b")]["status"] == "Uncertain"


def test_two_starts_do_not_crash_and_stay_visible():
    g = small("e1 type Event", "e1 ageAtEvent 7", "e2 type Event", "e2 ageAtEvent 34", "a type Feeling", "e2 ledTo a", "e1 ledTo a")
    late = next(s for s in g["statements"] if s["subject"] == "e2" and s["predicate"] == "ledTo")
    assert not late["inUse"] and late["note"] == st.CONFLICT
    a = reason.analyse(g, "participant_99")
    assert all(s["ok"] for s in a["steps"])
    assert [s["object"] for s in a["inferred"] if s["subject"] == "a" and s["predicate"] == "inPeriod"] == ["childhood"]


def test_new_value_replaces_and_withdrawal_removes_but_nothing_is_lost():
    old = small("a type Feeling", "b type Feeling", "a frequency often", "a causes b")
    out = {**fact("a causes b"), "reason": "gone"}
    new = st.update(old, dict(central_core="", entities=[], statements=[fact("a frequency rarely")], withdrawals=[out]),
                    "session_02", {"notes_intake": "mot pour mot"}, "2026-02-01")
    assert st.value(new, "a", "frequency") == "rarely" and ("a", "causes", "b") not in st.facts(new)
    assert len(new["statements"]) == len(old["statements"]) + 2
    d = st.diff(old, new)
    assert d["items"]["weakened"][0]["id"] == "a" and d["links"]["withdrawn"][0]["predicate"] == "causes"


# --- Rules ---------------------------------------------------------------------------
def test_smoke_test_still_gives_the_expected_results():
    out = subprocess.run([sys.executable, str(config.ROOT / "rules/rules_smoke_test.py")], capture_output=True, text=True).stdout
    flat = re.sub(r" +", " ", out)
    for line in ("Resource: ['running'] | HighBurden: ['anxiety', 'fear_of_abandonment']",
                 "hospital_stay band=- period=childhood before=['job_loss', 'moved_house', 'parents_separation']",
                 "parents_separation band=band_5_9 period=childhood", "family_change band=band_5_9 period=childhood",
                 "fear_of_abandonment band=band_5_9 period=childhood", "relationship_with_father band=- period=-",
                 "mutual loop: anxiety <-> ['sleep']", "InLoop: ['anxiety', 'sleep']", "relevantToLoop: {'running': ['sleep']}",
                 "childhoodRootOf: {'fear_of_abandonment': ['anxiety']}", "crossAxis: {'anxiety': ['sleep'], 'sleep': ['anxiety']}"):
        assert line in flat, line


def test_rules_come_only_from_the_yaml_file():
    rules = reason.load_rules()
    assert len(rules) == 22
    for f in (config.ROOT / "backend").rglob("*.py"):
        assert not re.search(r"\(\?\w+.*->", f.read_text(encoding="utf-8")), f"hand-written rule in {f.name}"


def test_every_rule_family_fires(demo):
    fired = {f["family"] for f in result(demo["session_03"], "Reasoner statements")["fired"] if f["count"]}
    assert fired >= {r["family"] for r in reason.load_rules()}


def test_every_inferred_triple_is_explained(demo):
    for snap in demo.values():
        assert result(snap, "Reasoner statements")["unexplained"] == []


def test_inferred_status_and_origin(demo):
    caps = {r["id"]: r["status_cap"] for r in reason.load_rules()}
    for snap in demo.values():
        status = {s["id"]: s["status"] if s["verified"] else "Uncertain" for s in snap["graph"]["statements"]}
        status |= {s["id"]: s["status"] for s in snap["analysis"]["inferred"]}
        for s in snap["analysis"]["inferred"]:
            assert s["statedBy"] == "reasoner" and s["derivedFrom"] and all(d in status for d in s["derivedFrom"])
            cap = caps.get(s["rule"], "inherit")
            assert s["status"] == weakest([status[d] for d in s["derivedFrom"]] + ([] if cap == "inherit" else [cap])), s


def test_both_inherit_and_cap_are_exercised(demo):
    i = demo["session_03"]["analysis"]["inferred"]
    assert any(s["rule"] == "AB1" and s["status"] == "ReportedFact" for s in i)                 # inherit, strong input
    assert any(s["rule"] == "IN2" and s["status"] == "ClinicalHypothesis" for s in i)           # inherit, weak input
    assert any(s["rule"] == "LO1" and s["status"] == "ReasonableInference" for s in i)          # two facts, capped
    assert all(s["status"] in ("ClinicalHypothesis", "Uncertain") for s in i if s["rule"] in ("LO4", "XA4"))


# --- The cases listed in the brief ------------------------------------------------------
def test_cases_of_the_brief(demo):
    snap = demo["session_03"]
    g, a = snap["graph"], snap["analysis"]
    one = lambda p, s: [x["object"] for x in inferred(snap, p, s)]
    assert one("inAgeBand", "hospital_stay") == [] and one("inPeriod", "hospital_stay") == ["childhood"]       # before age 5
    led = [o for s, p, o in st.facts(g) if s == "parents_separation" and p == "ledTo"]
    assert len({x for e in led for x in st.axes(g, e)}) >= 2                                                    # one event, two axes
    assert ("family_change", "causes", "mother_bond") in st.facts(g)
    assert one("inPeriod", "family_change") == ["childhood"]
    assert one("inPeriod", "mother_bond") == [] and one("inAgeBand", "mother_bond") == []                       # caused, so no period
    axes = {x for l in a["loops"] for e in l["nodes"] for x in st.axes(g, e)}
    assert axes >= {"MentalItem", "PhysicalItem"}                                                               # mental <-> physical loop
    assert "anxiety" in one("childhoodRootOf", "fear_of_abandonment")                                           # childhood root
    assert inferred(snap, "relevantToLoop")                                                                     # resource easing a loop item
    assert "choir" in demo["initial"]["analysis"]["under_used"]                                                 # under-used resource
    assert "fear_of_abandonment" in result(snap, "HermiT")["HighBurden"]


def test_one_input_three_axes_chain(demo):
    f = st.facts(demo["session_02"]["graph"])
    for k in (("parents_separation", "ledTo", "family_change"), ("parents_separation", "ledTo", "fear_of_abandonment"),
              ("fear_of_abandonment", "causes", "anxiety"), ("anxiety", "causes", "poor_sleep")):
        assert k in f


def test_events_are_ordered_by_before(demo):
    order = view.graph(demo["session_03"])["events"]
    ages = [int(a) for e in order if (a := st.value(demo["session_03"]["graph"], e, "ageAtEvent"))]
    assert ages == sorted(ages) and order[-1] == "first_salary"  # no age, so it cannot be placed


# --- SHACL and consistency ----------------------------------------------------------------
def test_shacl_passes(demo):
    for snap in demo.values():
        for name in ("SHACL: asserted", "SHACL: with inferred"):
            r = result(snap, name)
            assert r["conforms"] and r["violations"] == [] and r["statements_checked"] > 0


@pytest.mark.parametrize("field", ["statedBy", "status", "source"])
def test_broken_statement_fails_shacl(demo, field):
    g = copy.deepcopy(demo["initial"]["graph"])
    g["statements"][0][field] = None
    _, shared, personal, ind = reason.build(demo["initial"]["graph"], "participant_01")
    reason.write_statements(shared, personal, ind, g["statements"])
    r = reason.shacl(shared, personal)
    assert not r["conforms"] and r["violations"][0]["node"] == g["statements"][0]["id"]


def test_item_without_axis_and_bad_age_fail_shacl(demo):
    _, shared, personal, ind = reason.build(demo["initial"]["graph"], "participant_01")
    shared.Item("floating", namespace=personal)
    ind["merger"].ageAtEvent = -1
    assert {v["node"] for v in reason.shacl(shared, personal)["violations"]} == {"floating", "merger"}


def test_all_steps_ok_and_consistent(demo):
    for snap in demo.values():
        assert all(t["ok"] for t in snap["trace"])
        assert result(snap, "HermiT")["consistent"] is True


def test_contradiction_is_caught(demo):
    world, shared, personal, ind = reason.build(demo["initial"]["graph"], "participant_01")
    ind["fatigue"].is_a.append(shared.Event)
    with pytest.raises(ow.OwlReadyInconsistentOntologyError):
        with personal:
            ow.sync_reasoner_hermit(world, debug=0)


def test_both_loop_searches_agree(demo):
    for snap in demo.values():
        on_loop = set(result(snap, "SPARQL loops")["items_on_a_loop"])
        assert on_loop == {n for l in snap["analysis"]["loops"] for n in l["nodes"]}
        assert on_loop == {s["subject"] for s in inferred(snap, "type") if s["object"] == "InLoop"}


def test_saved_ontology_can_be_reopened(demo):
    path = config.RUNTIME / "participant_01" / "session_03.sqlite3"
    world = ow.World(filename=str(path), exclusive=False)
    try:
        n = len(list(world.sparql(f"SELECT ?s {{ ?s a <{sh.IRI}Statement> }}")))
    finally:
        world.close()
    assert n == len(demo["session_03"]["graph"]["statements"]) + len(demo["session_03"]["analysis"]["inferred"])


# --- What session 3 must change --------------------------------------------------------------
def test_session_3_changes(demo):
    a, b = demo["session_02"], demo["session_03"]
    assert loop_strength(b) < loop_strength(a)
    assert "choir" in [i["id"] for i in b["diff"]["items"]["strengthened"]]
    assert [i["id"] for i in b["diff"]["items"]["added"]] == ["recognised_anger"]
    assert {"poor_sleep", "checking"} <= {i["id"] for i in b["diff"]["items"]["weakened"]}
    assert b["diff"]["loops"]["weakened"] and "choir" not in b["analysis"]["under_used"]
    assert b["analysis"]["index"]["value"] < a["analysis"]["index"]["value"]
    assert st.axes(b["graph"], "choir") == ["PhysicalItem", "SocialItem"]  # now on two axes


def test_saved_answers_tell_the_expected_story(tmp_path, monkeypatch):
    """Uses the real cache folder (Claude's answers once they exist, else samples)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("LLM_MODE", "cache_first")
    monkeypatch.setattr(config, "CACHE", config.ROOT / "cache")
    monkeypatch.setattr(config, "RUNTIME", tmp_path)
    pid = pipeline.PARTICIPANT
    try:
        pipeline.precompute(pid)
    except client.LLMError as e:
        pytest.skip(f"No complete set of saved answers yet: {e}")
    a = pipeline.load(pid, "session_02")
    b = pipeline.add_session(pid, pipeline.read(pipeline.folder(pid) / "session_03.md"))
    assert all(t["ok"] for t in b["trace"]) and result(b, "SHACL: with inferred")["conforms"]
    assert a["analysis"]["loops"], "no maintenance loop found"
    assert b["diff"]["loops"]["weakened"] or b["diff"]["loops"]["broken"], "no loop got weaker"
    resources = {e for e in st.items(b["graph"]) if st.value(b["graph"], e, "polarity") == "resource"}
    assert resources & {i["id"] for i in b["diff"]["items"]["strengthened"]}, "no resource got stronger"
    assert b["diff"]["items"]["added"], "nothing new appeared"
    assert b["analysis"]["index"]["value"] < a["analysis"]["index"]["value"]


# --- Offline and errors --------------------------------------------------------------------------
def test_failed_precompute_keeps_the_old_demo(demo, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RUNTIME", tmp_path)
    pipeline.store(pipeline.PARTICIPANT, "initial", demo["initial"])

    def down(*a, **k):
        raise client.LLMError("offline")
    monkeypatch.setattr(client, "ask", down)
    with pytest.raises(client.LLMError):
        pipeline.precompute(pipeline.PARTICIPANT)
    assert pipeline.available(pipeline.PARTICIPANT) == ["initial"]


def test_offline_uses_saved_answers_with_a_badge(demo):
    for snap in demo.values():
        used = [t["badge"] for t in snap["trace"] if t.get("prompt")]
        assert used and set(used) <= {"cached", "sample"}


def test_failed_call_falls_back_to_saved_answer(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setenv("LLM_MODE", "live_first")

    def down(*a, **k):
        raise client.LLMError("offline")
    monkeypatch.setattr(client, "_live", down)
    with pytest.raises(client.LLMError):
        client.ask("t", "p")
    client.save(client.cache_key("p", None, config.model()), {"origin": "claude", "text": "saved", "ms": 1})
    assert client.ask("t", "p")["badge"] == "cached"


def test_samples_never_hide_the_real_thing(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setenv("LLM_MODE", "cache_first")
    client.save(client.cache_key("p", None, config.model()), {"origin": "sample", "text": "by hand", "ms": 0})
    monkeypatch.setattr(client, "_live", lambda *a, **k: {"origin": "claude", "text": "real", "ms": 1})
    assert client.ask("t", "p")["text"] == "real"


# --- Web server --------------------------------------------------------------------------------------
def test_api(demo):
    web = TestClient(app, raise_server_exceptions=False)
    base = "/participants/participant_01"
    for url in ("/participants", base, f"{base}/graph?session=initial", f"{base}/cartography?session=session_02",
                f"{base}/participant-version", f"{base}/trace?session=session_03"):
        assert web.get(url).status_code == 200, url
    g = web.get(f"{base}/graph?session=session_03").json()
    assert g["statements"] and g["schema"]["axes"] and any(l["inferred"] for l in g["links"])
    assert web.get("/patients").status_code == 404 and web.get("/participants/nobody").status_code == 404
    assert web.get(f"{base}/graph?session=../../x").status_code == 404
    post = lambda name, data: web.post(f"{base}/sessions", files={"file": (name, data)})
    assert post("a.pdf", b"x").status_code == 400
    assert post("a.md", b"\xff\xfe\x00").status_code == 400
    assert web.post(f"{base}/reset").json()["sessions"] == ["initial", "session_02"]
    assert "already in the map" in post("s.md", (DATA / "session_02.md").read_bytes()).text
    events = [json.loads(l) for l in post("session_03.md", (DATA / "session_03.md").read_bytes()).text.splitlines()]
    assert events[-1] == {"type": "finished", "session": "session_03"}
    assert "already loaded" in post("s.md", b"encore").text
