"""The practitioner's work notes on loops. Kept apart from the graph: nothing here reaches the reasoner."""
from __future__ import annotations

import json
from datetime import date

from backend import config, pipeline
from backend.treatments import loop_id

STATUSES = ("idea", "trying", "set aside")
MAX_TEXT = 2000


def _file(pid: str):
    return config.REVIEWS / f"{pid}_plan.json"


def _well_formed(n) -> bool:
    return (isinstance(n, dict) and isinstance(n.get("text"), str) and n.get("status") in STATUSES
            and isinstance(n.get("loop"), list) and all(isinstance(x, str) for x in n["loop"]))


def load(pid: str) -> dict[str, dict]:
    path = _file(pid)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict) and all(_well_formed(n) for n in data.values())
    except (OSError, ValueError, AssertionError) as e:
        raise pipeline.PipelineError(f"The saved work notes are damaged: reviews/{pid}_plan.json") from e
    return data


def save(pid: str, notes: dict[str, dict]) -> None:
    path = _file(pid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def note(pid: str, loop: list[str], text: str, status: str) -> dict[str, dict]:
    """Write, change or (with empty text) remove the note on one loop."""
    text = text.strip()
    if not loop or not all(isinstance(x, str) and x for x in loop):
        raise ValueError("Say which loop the note is about.")
    if status not in STATUSES:
        raise ValueError(f"The status must be one of: {', '.join(STATUSES)}.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"Keep the note under {MAX_TEXT} characters.")
    k = loop_id(loop)
    notes = {key: n for key, n in load(pid).items() if key != k}
    if text:
        notes[k] = {"loop": list(loop), "text": text, "status": status, "date": date.today().isoformat()}
    save(pid, notes)
    return notes
