"""The web server. Every error comes back as one plain sentence."""
from __future__ import annotations

import json
import queue
import threading

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from backend import config, pipeline
from backend.llm.client import LLMError
from backend.onto import engine
from backend.pipeline import PipelineError

app = FastAPI(title="Project 1984")
BUSY = threading.Lock()  # one new session at a time
MAX_BYTES = 200_000

PARTICIPANTS = {"participant_01": {
    "id": "participant_01", "name": "Mathilde CORVAIN", "age": 39, "code": "ID: OH-00001",
    "practitioner": {"name": "Dr. Inès Valmont", "role": "Psychiatrist", "initials": "IV"},
    "fictional": True, "dates": {"initial": "2026-10-05", "session_02": "2026-10-26", "session_03": "2026-11-23"}}}


@app.exception_handler(PipelineError)
def plain_error(_, e: PipelineError):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.exception_handler(Exception)
def unexpected(_, e: Exception):
    return JSONResponse({"detail": f"Unexpected problem: {type(e).__name__}"}, status_code=500)


def participant(pid: str) -> dict:
    if pid not in PARTICIPANTS:
        raise HTTPException(404, "Unknown participant")
    return PARTICIPANTS[pid]


def snap(pid: str, session: str | None) -> dict:
    participant(pid)
    have = pipeline.available(pid)
    if not have:
        raise HTTPException(503, "The demo is not prepared yet. Run: make precompute")
    session = session or have[-1]
    if session not in have:
        raise HTTPException(404, f"No data for session '{session}'")
    data = pipeline.load(pid, session)
    if data is None:
        raise HTTPException(500, f"The saved file for '{session}' is damaged. Run: make precompute")
    return data


@app.get("/participants")
def participants():
    return list(PARTICIPANTS.values())


@app.get("/participants/{pid}")
def one(pid: str):
    p, last = participant(pid), snap(pid, None)
    have = pipeline.available(pid)
    per = {s: pipeline.load(pid, s) for s in have}
    return {**p, "sessions": have, "index": {s: per[s]["analysis"]["index"] for s in have},
            "central_core": last["graph"]["central_core"], "symptom_onset": last["graph"]["symptom_onset"],
            "last_session": p["dates"][have[-1]], "has_key": bool(config.api_key()), "model": config.model(),
            "events": sorted((n for n in last["graph"]["nodes"] if n["category"] == "LifeEvent"), key=lambda n: n["date"]),
            "all_sessions_loaded": len(have) == len(pipeline.SESSIONS)}


@app.get("/participants/{pid}/graph")
def graph(pid: str, session: str | None = None):
    s = snap(pid, session)
    return {"session": s["session"], **s["graph"], "analysis": s["analysis"], "diff": s["diff"]}


@app.get("/participants/{pid}/cartography")
def cartography(pid: str, session: str | None = None):
    s = snap(pid, session)
    return {"session": s["session"], "cartography": s["cartography"], "reading": s["reading"], "badges": badges(s)}


@app.get("/participants/{pid}/participant-version")
def participant_version(pid: str):
    s = snap(pid, "initial")
    return {"text": s["participant_version"], "notice": "Draft: practitioner review required before sharing", "badges": badges(s)}


@app.get("/participants/{pid}/trace")
def trace(pid: str, session: str | None = None):
    s = snap(pid, session)
    return {"session": s["session"], "steps": s["trace"], "warnings": s["graph"]["warnings"],
            "weights": engine.STATUS_WEIGHT, "formula": engine.index.__doc__,
            "index": {k: pipeline.load(pid, k)["analysis"]["index"] for k in pipeline.available(pid)}}


def badges(s: dict) -> dict:
    return {t["name"]: t["badge"] for t in s["trace"] if t.get("badge") in ("live", "cached", "sample")}


@app.post("/participants/{pid}/reset")
def reset(pid: str):
    participant(pid)
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "A session is being processed. Wait for it to finish.")
    try:
        pipeline.reset(pid)
    finally:
        BUSY.release()
    return {"sessions": pipeline.available(pid)}


@app.post("/participants/{pid}/sessions")
async def add_session(pid: str, file: UploadFile = File(...)):
    participant(pid)
    if not (file.filename or "").lower().endswith((".md", ".txt")):
        raise HTTPException(400, "Please choose a .md or .txt file.")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(400, "This file is too big for a session note (limit 200 KB).")
    try:
        notes = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(400, "This file is not plain UTF-8 text.")
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "Another session is already being processed.")

    q: queue.Queue = queue.Queue()

    def work():
        try:
            done = pipeline.add_session(pid, notes, q.put)
            q.put({"type": "finished", "session": done["session"]})
        except (PipelineError, LLMError) as e:
            q.put({"type": "error", "message": str(e)})
        except Exception as e:
            q.put({"type": "error", "message": f"Unexpected problem: {type(e).__name__}"})
        finally:
            BUSY.release()
            q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def lines():
        while (event := q.get()) is not None:
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")
