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
from backend.onto import state as st  # noqa: E402
from backend.schema import Extraction, Update  # noqa: E402

S = json.loads((ROOT / "scripts/samples.json").read_text(encoding="utf-8"))
NOTE = "> SAMPLE TEXT, written by hand for testing. Not produced by Claude.\n\n"


def put(name, prompt, text, schema=None):
    key = client.cache_key(prompt, schema, config.model())
    old = client._read(key)
    if old and old.get("origin") != "sample":
        return old["text"]
    client.save(key, {"name": name, "origin": "sample", "model": "none (sample)", "text": text, "ms": 0, "prompt": prompt})
    return text


def node(r):
    i, cat, label, src, status, levels, strength, fr, en, *date = r
    return dict(id=i, category=cat, label=label, quote_fr=fr, quote_en=en, source=src, status=status,
                levels=levels, strength=strength, date=date[0] if date else "")


def link(r, src):
    a, rel, b, strength, status = r
    return dict(source_id=a, target_id=b, relation=rel, strength=strength, status=status, source=src)


def main() -> None:
    q, src = pipeline.sources_for(pipeline.PARTICIPANT)
    carto = put("P1", prompts.p1(q, src["notes_intake"]), NOTE + S["initial"]["p1"])
    x = dict(central_core=S["initial"]["core"], symptom_onset=S["initial"]["onset"],
             nodes=[node(r) for r in S["initial"]["nodes"]],
             links=[link(r, "notes_intake") for r in S["initial"]["links"]])
    text = put("Pass 2", prompts.pass2_initial(carto, src), json.dumps(x, ensure_ascii=False), prompts.EXTRACTION_SCHEMA)
    graph = st.start(Extraction.model_validate_json(text), src)
    put("P3", prompts.p3(carto), NOTE + S["initial"]["p3"])

    for session in ("session_02", "session_03"):
        d = S[session]
        notes = pipeline.read(pipeline.folder(pipeline.PARTICIPANT) / f"{session}.md")
        reading = put("P5", prompts.p5(carto, notes), NOTE + d["p5"])
        new = put("P4", prompts.p4(carto, notes), NOTE + d["p4"])
        u = dict(central_core=d["core"], added_nodes=[node(r) for r in d["nodes"]],
                 added_links=[link(r, session) for r in d["links"]],
                 node_changes=[dict(id=i, change=c, strength=n, reason=why, quote_fr=fr, quote_en=en, source=session)
                               for i, c, n, why, fr, en in d["node_changes"]],
                 link_changes=[dict(source_id=a, relation=r, target_id=b, change=c, strength=n, reason=why)
                               for a, r, b, c, n, why in d["link_changes"]])
        text = put("Pass 2", prompts.pass2_update(graph, session, reading, new, notes),
                   json.dumps(u, ensure_ascii=False), prompts.UPDATE_SCHEMA)
        src = {**src, session: notes}
        graph, carto = st.apply(graph, Update.model_validate_json(text), session, src), new
        print(session, "warnings:", graph["warnings"])
    print("unverified quotes:", [(n["id"], e["fr"]) for n in graph["nodes"] for e in n["evidence"] if not e["verified"]])


if __name__ == "__main__":
    main()
