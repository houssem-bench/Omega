from fastapi.testclient import TestClient

from backend import pipeline, treatments
from backend.llm import client, prompts
from backend.main import app

BASE = "/participants/participant_01"
MODEL = "test-model"


def test_host_prompt_keys_are_unchanged():
    """Pinned before P2 was added: a change here would lose every saved answer."""
    key = lambda prompt: client.cache_key(prompt, None, MODEL)
    assert key(prompts.p1("QUESTIONNAIRE", "NOTES")) == "15f7012cb582204b27e371507540e578"
    assert key(prompts.p3("CARTO")) == "4f544079a9411ce4026fff69af5e099a"
    assert key(prompts.p4("CARTO", "NOTES")) == "d4cb0e6559c57c6266a09052b7c3d85c"
    assert key(prompts.p5("CARTO", "NOTES")) == "c41d7e9e045ac34ca2919be7df53ed50"


def test_p2_prompt_is_the_host_text_word_for_word_and_its_key_is_stable():
    text = prompts.p2("CARTO")
    assert text == f"<cartographie>\nCARTO\n</cartographie>\n\n{prompts.host('p2_points')}\n\n{prompts.ENGLISH}"
    assert client.cache_key(text, None, MODEL) == client.cache_key(prompts.p2("CARTO"), None, MODEL)
    assert client.cache_key(text, None, MODEL) == "9482e910bb095b82e275c0675a3e12f0"


def test_p2_is_served_offline_after_p1_and_each_p4(demo):
    for session, snap in demo.items():
        steps = [t["name"] for t in snap["trace"] if t.get("prompt")]
        before = "P1 cartography" if session == "initial" else "P4 cartography update"
        assert steps[steps.index(before) + 1] == pipeline.P2
        p2 = next(t for t in snap["trace"] if t["name"] == pipeline.P2)
        assert p2["badge"] == "sample" and snap["points"].strip()


def test_treatments_show_p2_as_a_draft_anchored_in_the_graph(demo):
    out = TestClient(app).get(f"{BASE}/treatments").json()["points"]
    assert out["draft"] is True and out["badge"] == "sample" and out["sections"]
    points = [p for s in out["sections"] for p in s["points"]]
    assert all(p["text"] and not p["text"].startswith(("-", ">")) and "*" not in p["text"] for p in points)
    anchored = {a["id"]: a for p in points for a in p["anchors"]}
    checking = anchored["checking"]
    assert checking["loops"] and checking["status"] and all(q["quote_fr"] for q in checking["quotes"])
    assert "recognised_anger" in anchored  # an item added in session 3


def test_anchors_match_labels_whole_words_only():
    graph = {"entities": {"a": {"label": "Fatigue"}, "b": {"label": "Anger"}}, "statements": []}
    found = treatments.named_items(graph, ["a", "b"], "Fatigue, then dangerous moods")
    assert found == ["a"]
