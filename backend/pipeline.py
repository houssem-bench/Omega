"""The whole chain: documents -> host prompts -> graph -> reasoning -> snapshot."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from backend import config, reason
from backend.ingest import parser
from backend.llm import client, prompts
from backend.onto import statements as st
from backend.schema import Extraction, Update

PARTICIPANT = "participant_01"
SESSIONS = st.SESSIONS


class PipelineError(RuntimeError):
    """Something the presenter should read, in plain words."""


def folder(pid: str) -> Path:
    path = config.DATA / pid
    if not re.fullmatch(r"participant_\d{2}", pid) or not path.is_dir():
        raise PipelineError(f"Unknown participant: {pid}")
    return path


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").strip()


def snapshot_path(pid: str, session: str) -> Path:
    return config.RUNTIME / pid / f"{session}.json"


def load(pid: str, session: str) -> dict | None:
    try:
        return json.loads(snapshot_path(pid, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def available(pid: str) -> list[str]:
    return [s for s in SESSIONS if snapshot_path(pid, s).exists()]


def profile(pid: str) -> dict:
    return json.loads((folder(pid) / "profile.json").read_text(encoding="utf-8"))


def new_sqlite(pid: str, session: str) -> Path:
    """Where a run writes its ontology. store() puts it in place once the run has succeeded."""
    return config.RUNTIME / pid / f"{session}.new.sqlite3"


def store(pid: str, session: str, snap: dict) -> None:
    path = snapshot_path(pid, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    if new_sqlite(pid, session).exists():
        new_sqlite(pid, session).replace(path.with_suffix(".sqlite3"))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def reset(pid: str) -> None:
    """Forget session 3, so the live part can be rehearsed again."""
    snapshot_path(pid, "session_03").unlink(missing_ok=True)
    snapshot_path(pid, "session_03").with_suffix(".sqlite3").unlink(missing_ok=True)


class Run:
    """Collects the steps of one run and reports progress as it goes."""

    def __init__(self, emit=lambda event: None):
        self.emit, self.trace = emit, []

    def local(self, name: str, fn):
        self.emit({"type": "start", "step": name})
        t = time.perf_counter()
        out = fn()
        self.done({"name": name, "ok": True, "ms": round((time.perf_counter() - t) * 1000), "badge": "local"})
        return out

    def done(self, info: dict):
        self.trace.append(info)
        self.emit({"type": "done", "step": info["name"], "badge": info.get("badge"), "ms": info.get("ms"), "ok": info["ok"]})

    def ask(self, name: str, prompt: str, schema: dict | None = None, version: str = "") -> str:
        self.emit({"type": "start", "step": name})
        rec = client.ask(name, prompt, schema, lambda n: self.emit({"type": "progress", "step": name, "chars": n}), version)
        self.done({"name": name, "ok": True, "ms": rec["ms"], "badge": rec["badge"], "note": rec["note"],
                   "model": rec.get("model"), "prompt": prompt, "output": rec["text"] if schema else None})
        return rec["text"]

    def ask_json(self, name: str, prompt: str, schema: dict, shape):
        """Only the outer shape is checked here. Each statement is checked one by one later,
        so one bad statement is rejected and logged instead of losing the whole answer."""
        text = self.ask(name, prompt, schema, prompts.PASS2_VERSION)
        try:
            data = json.loads(text)
        except ValueError as e:
            raise PipelineError(f"{name}: Claude did not return valid JSON.") from e
        missing = [k for k in shape.model_fields if k not in data] if isinstance(data, dict) else list(shape.model_fields)
        if missing:
            raise PipelineError(f"{name}: the JSON is missing {', '.join(missing)}.")
        return data

    def reason(self, graph: dict, pid: str, sqlite: Path | None) -> dict:
        def tell(name, info):
            if info is None:
                self.emit({"type": "start", "step": name})
            else:
                self.emit({"type": "done", "step": name, "badge": "local", "ms": info["ms"], "ok": info["ok"]})

        a = reason.analyse(graph, pid, tell, sqlite)
        self.trace += [{**s, "badge": "local"} for s in a.pop("steps")]
        return a


P2 = "P2 points to work on"  # a host prompt: the practitioner reviews its answer, nothing is built from it


def sources_for(pid: str) -> tuple[str, dict[str, str]]:
    base = folder(pid)
    questionnaire = parser.as_text(parser.parse_pdf(base / "questionnaire.pdf"))
    return questionnaire, {"questionnaire": questionnaire, "notes_intake": read(base / "notes_intake.md")}


def run_initial(pid: str, run: Run) -> dict:
    questionnaire, src = run.local("PDF parse", lambda: sources_for(pid))
    carto = run.ask("P1 cartography", prompts.p1(questionnaire, src["notes_intake"]))
    points = run.ask(P2, prompts.p2(carto))
    data = run.ask_json("Pass 2 extraction", prompts.pass2_initial(carto, src), prompts.EXTRACTION_SCHEMA, Extraction)
    graph = st.start(data, src, profile(pid)["dates"]["initial"])
    analysis = run.reason(graph, pid, new_sqlite(pid, "initial"))
    participant = run.ask("P3 participant version", prompts.p3(carto))
    return {"session": "initial", "graph": graph, "analysis": analysis, "cartography": carto,
            "participant_version": participant, "points": points, "reading": None, "diff": None, "sources": src,
            "trace": run.trace}


def run_session(pid: str, prev: dict, session: str, notes: str, run: Run, keep: bool = True) -> dict:
    reading = run.ask("P5 session reading", prompts.p5(prev["cartography"], notes))
    carto = run.ask("P4 cartography update", prompts.p4(prev["cartography"], notes))
    points = run.ask(P2, prompts.p2(carto))
    data = run.ask_json("Pass 2 update", prompts.pass2_update(prev["graph"], session, reading, carto, notes),
                     prompts.UPDATE_SCHEMA, Update)
    src = {**prev["sources"], session: notes}
    graph = st.update(prev["graph"], data, session, src, profile(pid)["dates"][session])
    analysis = run.reason(graph, pid, new_sqlite(pid, session) if keep else None)
    return {"session": session, "graph": graph, "analysis": analysis, "cartography": carto,
            "participant_version": prev["participant_version"], "points": points, "reading": reading,
            "diff": compare(prev, graph, analysis), "sources": src, "trace": run.trace}


def compare(prev: dict, graph: dict, analysis: dict) -> dict:
    """What changed since the previous version, loops included."""
    d = st.diff(prev["graph"], graph)
    key = lambda l: tuple(l["nodes"])
    old, new = {key(l): l for l in prev["analysis"]["loops"]}, {key(l): l for l in analysis["loops"]}
    d["loops"] = {
        "formed": [list(k) for k in new if k not in old], "broken": [list(k) for k in old if k not in new],
        "weakened": [list(k) for k in new if k in old and new[k]["strength"] < old[k]["strength"]],
        "strengthened": [list(k) for k in new if k in old and new[k]["strength"] > old[k]["strength"]]}
    return d


def add_session(pid: str, notes: str, emit=lambda e: None) -> dict:
    """The live step: read one new session note and save the new version."""
    notes = notes.replace("\r\n", "\n").lstrip("﻿").strip()
    if not notes:
        raise PipelineError("This file is empty.")
    have = available(pid)
    if not have:
        raise PipelineError("No starting map yet. Run: make precompute")
    if len(have) == len(SESSIONS):
        raise PipelineError("Session 3 is already loaded. Press Reset to rehearse again.")
    prev = load(pid, have[-1])
    if notes in prev["sources"].values():
        raise PipelineError("This session is already in the map. Choose session_03.md.")
    session = SESSIONS[len(have)]
    snap = run_session(pid, prev, session, notes, Run(emit))
    store(pid, session, snap)
    return snap


def precompute(pid: str, emit=lambda e: None) -> None:
    """Build initial and session 2, and save Claude's answers for session 3."""
    base = folder(pid)
    first = run_initial(pid, Run(emit))
    second = run_session(pid, first, "session_02", read(base / "session_02.md"), Run(emit))
    run_session(pid, second, "session_03", read(base / "session_03.md"), Run(emit), keep=False)  # fills the cache
    # Only now is the old version replaced, so a failed run never empties the demo.
    reset(pid)
    for session, snap in (("initial", first), ("session_02", second)):
        for t in snap["trace"]:
            if t.get("badge") == "live":  # true now, but it will be shown later
                t["badge"] = "cached"
        store(pid, session, snap)
