"""Write hand-made SAMPLE answers so the app runs before an API key exists.

They were not produced by Claude and the app labels them "sample".
A sample never replaces a real saved answer. Run: python scripts/make_samples.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import config, pipeline  # noqa: E402
from backend.llm import client, prompts  # noqa: E402
from backend.onto import statements as st  # noqa: E402

S = json.loads((ROOT / "scripts/samples.json").read_text(encoding="utf-8"))
NOTE = "> SAMPLE TEXT, written by hand for testing. Not produced by Claude.\n\n"


def put(name, prompt, text, schema=None, version=""):
    key = client.cache_key(prompt, schema, config.model(), version)
    old = client._read(key)
    if old and (old.get("origin") != "sample" or old["text"] == text):
        return old["text"]
    client.save(key, {"name": name, "origin": "sample", "model": "none (sample)", "text": text, "ms": 0, "prompt": prompt})
    return text


def statements(groups: list) -> list:
    """[source, statedBy, status, French quote, English, [facts]] -> one statement per fact."""
    out = []
    for src, by, status, fr, en, facts in groups:
        for fact in facts:
            s, p, o = fact.split()
            out.append(dict(subject=s, predicate=p, object=o, statedBy=by, status=status, source=src, quote_fr=fr, quote_en=en))
    return out


def entities(labels: dict) -> list:
    return [dict(id=k, label=v) for k, v in labels.items()]


def main() -> None:
    d = S["initial"]
    q, src = pipeline.sources_for(pipeline.PARTICIPANT)
    dates = pipeline.profile(pipeline.PARTICIPANT)["dates"]
    carto = put("P1", prompts.p1(q, src["notes_intake"]), NOTE + d["p1"])
    put("P2", prompts.p2(carto), NOTE + d["p2"])
    x = dict(central_core=d["core"], symptom_onset=d["onset"], entities=entities(d["entities"]), statements=statements(d["statements"]))
    text = put("Pass 2", prompts.pass2_initial(carto, src), json.dumps(x, ensure_ascii=False), prompts.EXTRACTION_SCHEMA, prompts.PASS2_VERSION)
    graph = st.start(json.loads(text), src, dates["initial"])
    put("P3", prompts.p3(carto), NOTE + d["p3"])
    report("initial", graph)
    for session in ("session_02", "session_03"):
        d = S[session]
        notes = pipeline.read(pipeline.folder(pipeline.PARTICIPANT) / f"{session}.md")
        reading = put("P5", prompts.p5(carto, notes), NOTE + d["p5"])
        new = put("P4", prompts.p4(carto, notes), NOTE + d["p4"])
        put("P2", prompts.p2(new), NOTE + d["p2"])
        u = dict(central_core=d["core"], entities=entities(d["entities"]), statements=statements(d["statements"]), withdrawals=[])
        text = put("Pass 2", prompts.pass2_update(graph, session, reading, new, notes), json.dumps(u, ensure_ascii=False),
                   prompts.UPDATE_SCHEMA, prompts.PASS2_VERSION)
        src = {**src, session: notes}
        graph, carto = st.update(graph, json.loads(text), session, src, dates[session]), new
        report(session, graph)


def report(session: str, graph: dict) -> None:
    print(session, "| items", len(st.items(graph)), "| events", len(st.events(graph)), "| statements", len(graph["statements"]),
          "| rejected", graph["rejected"], "| unverified", [(s["subject"], s["quote_fr"]) for s in graph["statements"] if not s["verified"]])


if __name__ == "__main__":
    main()
