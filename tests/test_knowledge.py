from fastapi.testclient import TestClient

from backend import knowledge, reason
from backend.main import app
from backend.onto import shared as sh


def test_every_rule_is_described():
    assert set(knowledge.SENTENCES) == {r["id"] for r in reason.load_rules()}


def test_knowledge_api(demo):
    k = TestClient(app).get("/knowledge").json()
    classes = {c["name"]: c for a in k["axes"] for c in a["classes"]}
    assert set(classes) == set(sh.CLASSES) and all(c["definition"] for c in classes.values())
    assert classes["Feeling"]["items"] and classes["Feeling"]["alignment"]["term"].startswith("MFOEM")
    assert len(k["rules"]) == 22 and {r["name"] for r in k["relations"]} >= set(sh.RELATIONS)
    assert [d["name"] for d in k["defined"]] == ["Resource", "HighBurden"] and k["defined"][0]["items"]
