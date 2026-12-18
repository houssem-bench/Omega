"""The web server. Every error comes back as one plain sentence."""
from __future__ import annotations

import json
import queue
import threading
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from backend import concepts, config, dashboard, documents, knowledge, pipeline, plan, results, reason, review, treatments, view
from backend.llm.client import LLMError
from backend.onto.shared.values import STATUS_WEIGHT
from backend.pipeline import PipelineError

app = FastAPI(title="Project 1984")
BUSY = threading.Lock()  # one new session at a time
MAX_BYTES = 200_000

PARTICIPANTS = {pipeline.PARTICIPANT: pipeline.profile(pipeline.PARTICIPANT)}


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
    data = review.effective(pid, session)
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
    per = {s: review.effective(pid, s) for s in have}
    shown = view.graph(last)
    by_id = {n["id"]: n for n in shown["nodes"]}
    return {**p, "sessions": have, "index": {s: per[s]["analysis"]["index"] for s in have},
            "central_core": last["graph"]["central_core"], "symptom_onset": last["graph"]["symptom_onset"],
            "last_session": p["dates"][have[-1]], "has_key": bool(config.api_key()), "model": config.model(),
            "events": [by_id[e] for e in shown["events"]],
            "all_sessions_loaded": len(have) == len(pipeline.SESSIONS),
            "warning": next((v["warning"] for v in per.values() if v.get("warning")), "")}


@app.get("/participants/{pid}/graph")
def graph(pid: str, session: str | None = None):
    return view.graph(snap(pid, session))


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
    return {"session": s["session"], "steps": s["trace"], "rejected": s["graph"]["rejected"],
            "statements": s["graph"]["statements"], "schema": view.schema(),
            "weights": STATUS_WEIGHT, "formula": reason.index.__doc__,
            "index": {k: review.effective(pid, k)["analysis"]["index"] for k in pipeline.available(pid)}}


@app.get("/participants/{pid}/documents")
def document_list(pid: str):
    return documents.listing(snap(pid, None))


@app.get("/participants/{pid}/documents/{doc}")
def document(pid: str, doc: str):
    s = snap(pid, None)
    if doc not in s["sources"]:
        raise HTTPException(404, "Unknown document")
    return documents.detail(s, doc)


@app.get("/knowledge")
def ontology(session: str | None = None):
    return knowledge.describe(snap(pipeline.PARTICIPANT, session))


class Decision(BaseModel):
    key: str
    verdict: Literal["accept", "reject", "correct", "undo"]
    reason: str = ""
    change: dict[str, str] | None = None


def _deciding(pid: str, act, d: Decision):
    participant(pid)
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "Something else is being processed. Try again in a moment.")
    try:
        return act(pid, d.key, d.verdict, d.reason, d.change)
    except KeyError:
        raise HTTPException(404, "This statement no longer exists.")
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        BUSY.release()


@app.post("/participants/{pid}/reviews")
def add_review(pid: str, d: Decision):
    return _deciding(pid, review.decide, d)


@app.post("/participants/{pid}/reviews/preview")
def preview_review(pid: str, d: Decision):
    return _deciding(pid, review.preview, d)


@app.get("/participants/{pid}/reviews/summary")
def review_summary(pid: str):
    participant(pid)
    return results.summary(pid)


@app.get("/participants/{pid}/reviews/export")
def review_export(pid: str):
    participant(pid)
    return Response(results.export(pid), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="reviews.csv"'})


@app.get("/participants/{pid}/treatments")
def treatment_options(pid: str):
    return treatments.describe(snap(pid, None), plan.load(pid))


@app.get("/participants/{pid}/dashboard")
def overview(pid: str):
    snap(pid, None)  # the same checks as the other pages
    return dashboard.build(pid, concepts.counts(pid))


class Concept(BaseModel):
    term: str
    quote: str
    document: str


class ConceptVerdict(BaseModel):
    verdict: Literal["pending", "map", "child", "reject"]
    target: str | None = None


@app.get("/participants/{pid}/concepts")
def concept_list(pid: str):
    participant(pid)
    return concepts.listing(pid)


@app.post("/participants/{pid}/concepts")
def concept_add(pid: str, c: Concept):
    participant(pid)
    try:
        concepts.propose(pid, c.term, c.quote, c.document)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return concepts.listing(pid)


@app.get("/participants/{pid}/concepts/export")
def concept_export(pid: str):
    participant(pid)
    return Response(concepts.export(pid), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="proposed-classes.csv"'})


@app.post("/participants/{pid}/concepts/{cid}")
def concept_decide(pid: str, cid: str, v: ConceptVerdict):
    participant(pid)
    try:
        concepts.decide(pid, cid, v.verdict, v.target)
    except KeyError:
        raise HTTPException(404, "Unknown concept")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return concepts.listing(pid)


class Note(BaseModel):
    loop: list[str]
    text: str = ""
    status: str = "idea"


@app.put("/participants/{pid}/treatments/notes")
def work_note(pid: str, n: Note):
    participant(pid)
    try:
        plan.note(pid, n.loop, n.text, n.status)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return treatments.describe(snap(pid, None), plan.load(pid))


class Fact(BaseModel):
    document: str
    subject: str
    predicate: str
    object: str
    status: str
    quote: str


@app.post("/participants/{pid}/facts")
def add_fact(pid: str, f: Fact):
    participant(pid)
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "Something else is being processed. Try again in a moment.")
    try:
        return review.add(pid, f.document, f.subject, f.predicate, f.object, f.status, f.quote)
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        BUSY.release()


class Accept(BaseModel):
    keys: list[str]


@app.post("/participants/{pid}/reviews/accept")
def accept_reviews(pid: str, body: Accept):
    participant(pid)
    if not BUSY.acquire(blocking=False):
        raise HTTPException(409, "Something else is being processed. Try again in a moment.")
    try:
        return {"accepted": review.accept(pid, body.keys)}
    finally:
        BUSY.release()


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
