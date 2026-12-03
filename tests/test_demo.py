import json

import owlready2 as ow
import pytest
from fastapi.testclient import TestClient

from backend import config, pipeline
from backend.ingest import parser
from backend.llm import client, prompts
from backend.main import app
from backend.onto import engine, state as st
from backend.schema import Extraction

DATA = config.DATA / "participant_01"
LOOP = {"night_waking", "fatigue", "fear_of_mistakes", "checking"}


def result(snap, name):
    return next(t["result"] for t in snap["trace"] if t["name"] == name)


def loop_strength(snap):
    return next(l["strength"] for l in snap["analysis"]["loops"] if set(l["nodes"]) == LOOP)


def support_of(snap, rid):
    return sum(l["strength"] for l in snap["graph"]["links"] if l["source_id"] == rid and l["relation"] == "supports")


# --- PDF ---------------------------------------------------------------
def test_every_question_recovered():
    template = json.loads(parser.TEMPLATE.read_text(encoding="utf-8"))
    answers = json.loads((DATA / "src/answers.json").read_text(encoding="utf-8"))
    parsed = parser.parse_pdf(DATA / "questionnaire.pdf")
    questions = [(s["title"], q) for s in template["sections"] for q in s["questions"]]
    assert len(questions) == 44 and parsed["missing"] == []
    for title, q in questions:
        assert parsed["sections"][title][q["heading"]] == answers[q["id"]]


def test_page_furniture_removed():
    text = parser.as_text(parser.parse_pdf(DATA / "questionnaire.pdf"))
    assert "viewform" not in text and " sur " not in text.split("Page ")[-1][:8]


def test_pypdf_fallback(monkeypatch):
    import pdfplumber
    monkeypatch.setattr(pdfplumber, "open", lambda *a, **k: 1 / 0)
    assert parser.parse_pdf(DATA / "questionnaire.pdf")["missing"] == []


def test_wrong_pdf_is_refused():
    with pytest.raises(parser.ParseError):
        parser.parse_text("Une facture sans rapport")


# --- Prompts -----------------------------------------------------------
def test_host_prompts_sent_word_for_word():
    p1 = prompts.host("p1_initial")
    assert prompts.p1("Q", "N").startswith(p1[: p1.index(prompts.P1_SLOT_START)])
    for sent in (prompts.p1("Q", "N"), prompts.p3("C"), prompts.p4("C", "N"), prompts.p5("C", "N")):
        assert sent.endswith(prompts.ENGLISH) and "[ICI" not in sent


# --- Graph data --------------------------------------------------------
def test_every_node_has_status_and_checked_quote(demo):
    for snap in demo.values():
        for n in snap["graph"]["nodes"]:
            assert n["status"] in engine.STATUS_WEIGHT and isinstance(n["verified"], bool)
            for e in n["evidence"]:
                assert e["verified"] == st.quote_found(e["fr"], snap["sources"][e["source"]])


def test_invented_quote_is_flagged_not_dropped():
    bad = dict(id="x", category="Emotion", label="X", quote_fr="une phrase jamais dite", quote_en="y",
               source="notes_intake", status="Uncertain", levels=["Affective"], strength=1, date="")
    g = st.start(Extraction(central_core="c", symptom_onset="o", nodes=[bad], links=[]), {"notes_intake": "autre texte"})
    assert len(g["nodes"]) == 1 and g["nodes"][0]["verified"] is False


def test_extra_fields_refused():
    with pytest.raises(ValueError):
        Extraction.model_validate({"central_core": "", "symptom_onset": "", "nodes": [], "links": [], "diagnosis": "x"})


# --- Reasoning ---------------------------------------------------------
def test_all_steps_ok_and_consistent(demo):
    for snap in demo.values():
        assert all(t["ok"] for t in snap["trace"])
        assert result(snap, "HermiT")["consistent"] is True


def test_contradiction_is_caught(demo):
    world, onto, ind = engine.build(demo["initial"]["graph"])
    ind["fatigue"].is_a.append(onto.Emotion)
    with pytest.raises(ow.OwlReadyInconsistentOntologyError):
        with onto:
            ow.sync_reasoner_hermit(world, debug=0)


def test_written_loop_is_found_both_ways(demo):
    snap = demo["initial"]
    assert any(set(l["nodes"]) == LOOP for l in snap["analysis"]["loops"])
    on_loop = set(result(snap, "SPARQL loops")["nodes_on_a_loop"])
    assert on_loop == {n for l in snap["analysis"]["loops"] for n in l["nodes"]}


def test_rules_fire(demo):
    fired = result(demo["initial"], "Pellet + SWRL")["bindings"]
    assert ["night_rumination", "night_waking"] in fired["inMutualLoop"] and fired["leverOn"]


def test_choir_goes_from_under_used_to_used(demo):
    assert "choir" in demo["initial"]["analysis"]["under_used"]
    assert "choir" not in demo["session_03"]["analysis"]["under_used"]


# --- What session 3 must change ----------------------------------------
def test_session_3_changes(demo):
    a, b = demo["session_02"], demo["session_03"]
    assert loop_strength(b) < loop_strength(a)
    assert support_of(b, "choir") > support_of(a, "choir")
    assert b["analysis"]["index"]["value"] < a["analysis"]["index"]["value"]
    assert len(b["diff"]["nodes"]["added"]) == 1
    assert b["diff"]["nodes"]["weakened"] and b["diff"]["nodes"]["strengthened"] and b["diff"]["loops"]["weakened"]


# --- The answers the demo will really use ------------------------------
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
    assert all(t["ok"] for t in b["trace"])
    assert a["analysis"]["loops"], "no maintenance loop found"
    assert b["diff"]["loops"]["weakened"] or b["diff"]["loops"]["broken"], "no loop got weaker"
    resources = {n["id"] for n in b["graph"]["nodes"] if n["category"] == "Resource"}
    assert any(support_of(b, r) > support_of(a, r) for r in resources), "no resource got stronger"
    assert b["diff"]["nodes"]["added"], "nothing new appeared"
    assert b["analysis"]["index"]["value"] < a["analysis"]["index"]["value"]


def test_failed_precompute_keeps_the_old_demo(demo, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RUNTIME", tmp_path)
    pipeline.store(pipeline.PARTICIPANT, "initial", demo["initial"])

    def down(*a, **k):
        raise client.LLMError("offline")
    monkeypatch.setattr(client, "ask", down)
    with pytest.raises(client.LLMError):
        pipeline.precompute(pipeline.PARTICIPANT)
    assert pipeline.available(pipeline.PARTICIPANT) == ["initial"]


def test_precomputed_answers_are_never_called_live(demo):
    for s in ("initial", "session_02"):
        assert all(t.get("badge") != "live" for t in demo[s]["trace"])


# --- Offline and errors ------------------------------------------------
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


# --- Web server --------------------------------------------------------
def test_api(demo):
    web = TestClient(app, raise_server_exceptions=False)
    base = "/participants/participant_01"
    for url in ("/participants", base, f"{base}/graph?session=initial", f"{base}/cartography?session=session_02",
                f"{base}/participant-version", f"{base}/trace?session=session_03"):
        assert web.get(url).status_code == 200, url
    assert web.get("/participants/nobody").status_code == 404
    assert web.get(f"{base}/graph?session=../../x").status_code == 404
    post = lambda name, data: web.post(f"{base}/sessions", files={"file": (name, data)})
    assert post("a.pdf", b"x").status_code == 400
    assert post("a.md", b"\xff\xfe\x00").status_code == 400
    assert web.post(f"{base}/reset").json()["sessions"] == ["initial", "session_02"]
    assert "already in the map" in post("s.md", (DATA / "session_02.md").read_bytes()).text
    events = [json.loads(l) for l in post("session_03.md", (DATA / "session_03.md").read_bytes()).text.splitlines()]
    assert events[-1] == {"type": "finished", "session": "session_03"}
    assert "already loaded" in post("s.md", b"encore").text
