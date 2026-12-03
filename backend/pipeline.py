"""The whole chain: documents -> host prompts -> graph -> reasoning -> snapshot."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from pydantic import ValidationError

from backend import config
from backend.ingest import parser
from backend.llm import client, prompts
from backend.onto import engine, state as st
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


def store(pid: str, session: str, snap: dict) -> None:
    path = snapshot_path(pid, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def reset(pid: str) -> None:
    """Forget session 3, so the live part can be rehearsed again."""
    snapshot_path(pid, "session_03").unlink(missing_ok=True)


def wipe(pid: str) -> None:
    shutil.rmtree(config.RUNTIME / pid, ignore_errors=True)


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

    def ask(self, name: str, prompt: str, schema: dict | None = None) -> str:
        self.emit({"type": "start", "step": name})
        rec = client.ask(name, prompt, schema, lambda n: self.emit({"type": "progress", "step": name, "chars": n}))
        self.done({"name": name, "ok": True, "ms": rec["ms"], "badge": rec["badge"], "note": rec["note"],
                   "model": rec.get("model"), "prompt": prompt, "output": rec["text"] if schema else None})
        return rec["text"]

    def ask_json(self, name: str, prompt: str, schema: dict, shape):
        text = self.ask(name, prompt, schema)
        try:
            return shape.model_validate_json(text)
        except ValidationError as e:
            raise PipelineError(f"{name}: the JSON does not have the right shape ({e.error_count()} problems).") from e

    def reason(self, graph: dict) -> dict:
        def tell(name, info):
            if info is None:
                self.emit({"type": "start", "step": name})
            else:
                self.emit({"type": "done", "step": name, "badge": "local", "ms": info["ms"], "ok": info["ok"]})

        a = engine.analyse(graph, tell)
        self.trace += [{**s, "badge": "local"} for s in a.pop("steps")]
        return a


def sources_for(pid: str) -> tuple[str, dict[str, str]]:
    base = folder(pid)
    questionnaire = parser.as_text(parser.parse_pdf(base / "questionnaire.pdf"))
    return questionnaire, {"questionnaire": questionnaire, "notes_intake": read(base / "notes_intake.md")}


def run_initial(pid: str, run: Run) -> dict:
    questionnaire, src = run.local("PDF parse", lambda: sources_for(pid))
    carto = run.ask("P1 cartography", prompts.p1(questionnaire, src["notes_intake"]))
    x = run.ask_json("Pass 2 extraction", prompts.pass2_initial(carto, src), prompts.EXTRACTION_SCHEMA, Extraction)
    graph = st.start(x, src)
    analysis = run.reason(graph)
    participant = run.ask("P3 participant version", prompts.p3(carto))
    return {"session": "initial", "graph": graph, "analysis": analysis, "cartography": carto,
            "participant_version": participant, "reading": None, "diff": None, "sources": src, "trace": run.trace}


def run_session(prev: dict, session: str, notes: str, run: Run) -> dict:
    reading = run.ask("P5 session reading", prompts.p5(prev["cartography"], notes))
    carto = run.ask("P4 cartography update", prompts.p4(prev["cartography"], notes))
    u = run.ask_json("Pass 2 update", prompts.pass2_update(prev["graph"], session, reading, carto, notes),
                     prompts.UPDATE_SCHEMA, Update)
    src = {**prev["sources"], session: notes}
    graph = st.apply(prev["graph"], u, session, src)
    analysis = run.reason(graph)
    d = st.diff(prev["graph"], graph)
    key = lambda l: tuple(l["nodes"])
    old, new = {key(l): l for l in prev["analysis"]["loops"]}, {key(l): l for l in analysis["loops"]}
    d["loops"] = {
        "formed": [list(k) for k in new if k not in old], "broken": [list(k) for k in old if k not in new],
        "weakened": [list(k) for k in new if k in old and new[k]["strength"] < old[k]["strength"]],
        "strengthened": [list(k) for k in new if k in old and new[k]["strength"] > old[k]["strength"]]}
    return {"session": session, "graph": graph, "analysis": analysis, "cartography": carto,
            "participant_version": prev["participant_version"], "reading": reading, "diff": d, "sources": src, "trace": run.trace}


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
    snap = run_session(prev, session, notes, Run(emit))
    store(pid, session, snap)
    return snap


def precompute(pid: str, emit=lambda e: None) -> None:
    """Build initial and session 2, and save Claude's answers for session 3."""
    base = folder(pid)
    first = run_initial(pid, Run(emit))
    second = run_session(first, "session_02", read(base / "session_02.md"), Run(emit))
    run_session(second, "session_03", read(base / "session_03.md"), Run(emit))  # fills the cache, not shown yet
    # Only now is the old version replaced, so a failed run never empties the demo.
    wipe(pid)
    for session, snap in (("initial", first), ("session_02", second)):
        for t in snap["trace"]:
            if t.get("badge") == "live":  # true now, but it will be shown later
                t["badge"] = "cached"
        store(pid, session, snap)
