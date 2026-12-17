"""What the practitioner's reviews say about the extraction: counts for the report, and an export."""
from __future__ import annotations

import csv
import io

from backend import documents, pipeline, review

OUTCOMES = {"accepted": "accepted", "bulk": "accepted in bulk", "rejected": "rejected",
            "corrected": "corrected", "pending": "", "added": "added by practitioner"}
CERTAINTY = ["ReportedFact", "ReasonableInference", "ClinicalHypothesis", "Uncertain"]


def _rows(pid: str) -> tuple[list[dict], bool]:
    snap = pipeline.load(pid, pipeline.available(pid)[-1])  # the latest version holds every statement
    decisions = review.load(pid)
    rows = []
    for s in snap["graph"]["statements"]:
        if not review.reviewable(s):
            continue
        d = decisions.get(review.key_of(s), {})
        outcome = {"accept": "bulk" if d.get("bulk") else "accepted", "reject": "rejected",
                   "correct": "corrected"}.get(d.get("verdict"), "pending")
        rows.append({"s": s, "d": d, "outcome": outcome})
    for d in decisions.values():
        if d["verdict"] == "add":
            rows.append({"s": {**d["statement"], "verified": True}, "d": d, "outcome": "added"})
    return rows, any(t.get("badge") == "sample" for t in snap["trace"])


def _count(rows: list[dict], name: str) -> dict:
    return {"name": name, "statements": len(rows),
            **{o: sum(r["outcome"] == o for r in rows) for o in OUTCOMES}}


def summary(pid: str) -> dict:
    rows, sample = _rows(pid)
    added = sum(r["outcome"] == "added" for r in rows)
    rows = [r for r in rows if r["outcome"] != "added"]  # not extracted, so not part of the rates
    docs = dict.fromkeys(r["s"]["source"] for r in rows)
    return {"added": added, "sample": sample, "total": _count(rows, "All"),
            "by_document": [_count([r for r in rows if r["s"]["source"] == d], documents.NAMES.get(d, d)) for d in docs],
            "by_certainty": [_count([r for r in rows if r["s"]["status"] == c], c) for c in CERTAINTY]}


def _cell(value) -> str:
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export(pid: str) -> str:
    rows, sample = _rows(pid)
    columns = ["document", "subject", "predicate", "object", "certainty", "quote_found", "quote",
               "decision", "reason", "corrected_to", "date", "sample_answers"]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(columns)
    for r in rows:
        s, d = r["s"], r["d"]
        change = d.get("change") or {}
        w.writerow(map(_cell, [s["source"], s["subject"], s["predicate"], s["object"], s["status"],
                               "yes" if s["verified"] else "no", s["quote_fr"], OUTCOMES[r["outcome"]],
                               d.get("reason", ""), " / ".join(change.values()), d.get("date", ""),
                               "yes" if sample else "no"]))
    return "\ufeff" + out.getvalue()  # the mark lets Excel read the accents
