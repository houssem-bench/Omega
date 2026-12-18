"""Terms the schema lacks, matched by spelling against known labels. The practitioner decides; the schema is never written."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path

import rdflib
import yaml
from rapidfuzz import fuzz, utils
from rdflib.namespace import RDFS

from backend import config, pipeline
from backend.onto import bfo
from backend.onto import shared as sh
from backend.onto import statements as st
from backend.onto.shared.values import VALUES
from backend.results import _cell

VERDICTS = ("pending", "map", "child", "reject")
MAX_TERM = 100
SHOWN = 3
MIN_WORD = 3


LEXICON = Path(__file__).with_name("concepts_lexicon.yaml")
MAX_TERMS = 30


def _spaced(name: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).lower()


def fold(text: str) -> str:
    """Lower case, no accents: 'Anxiété' and 'anxiete' match."""
    return utils.default_process(unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode())


@lru_cache(maxsize=1)
def lexicon() -> dict:
    data = yaml.safe_load(LEXICON.read_text(encoding="utf-8")) or {}
    terms = data.get("terms") or {}
    if len(terms) > MAX_TERMS:
        raise ValueError(f"concepts_lexicon.yaml: keep the terms to {MAX_TERMS} at most.")
    return {"classes": data.get("classes") or {}, "values": data.get("values") or {},
            "terms": {fold(k): str(v) for k, v in terms.items()}}


@lru_cache(maxsize=1)
def labels() -> tuple[dict, ...]:
    """Every label a new term may be matched against: schema classes, value lists, and the BFO modules, in English and French."""
    fr = lexicon()
    out = [{"id": c, "label": c, "source": "schema", "lang": "en", "text": f"{_spaced(c)} {text}"} for c, text in sh.CLASSES.items()]
    out += [{"id": c, "label": c, "source": "schema", "lang": "fr", "text": text} for c, text in fr["classes"].items()
            if c in sh.CLASSES]
    for p, vs in VALUES.items():
        out += [{"id": f"{p}={v}", "label": f"{v} ({p})", "source": "value", "lang": "en", "text": v} for v in vs]
        out += [{"id": f"{p}={v}", "label": f"{v} ({p})", "source": "value", "lang": "fr", "text": word}
                for v, word in (fr["values"].get(p) or {}).items() if v in vs]
    seen = set()
    for f in bfo.IMPORT_FILES:
        g = rdflib.Graph()
        g.parse(bfo.IMPORTS / f, format="xml")
        for s, prop, o in g:
            # rdfs:label in any language, and any other French text (MFOEM keeps translations in an annotation).
            if not isinstance(o, rdflib.Literal) or not (prop == RDFS.label or o.language == "fr"):
                continue
            term = str(s).rsplit("/", 1)[-1].rsplit("#", 1)[-1]
            if (term, str(o)) not in seen and "_" in term:
                seen.add((term, str(o)))
                out.append({"id": term, "label": str(o), "source": term.split("_")[0], "lang": o.language or "en",
                            "text": str(o)})
    return tuple(out)


def _queries(term: str) -> dict[str, str | None]:
    """The term itself, plus the English of each French word of it found in the lexicon."""
    words = fold(term)
    out: dict[str, str | None] = {term: None}
    for fr, en in lexicon()["terms"].items():
        if re.search(rf"(?<!\w){re.escape(fr)}(?!\w)", words):
            out.setdefault(en, fr)
    return out


def _shares_a_word(query: str, text: str) -> bool:
    """True if a whole word of the query (accents and case ignored) is a whole word of the text.
    So 'anger' never matches inside 'dangerous'. Words under MIN_WORD letters ('du', 'de') do not count."""
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in query.split() if len(w) >= MIN_WORD)


def candidates(term: str) -> list[dict]:
    known = labels()
    texts = [fold(k["text"]) for k in known]
    best: dict[str, dict] = {}
    for query, via in _queries(term).items():
        q = fold(query)
        for i, text in enumerate(texts):
            if not _shares_a_word(q, text):
                continue
            score, k = fuzz.token_set_ratio(q, text), known[i]
            if k["id"] not in best or score > best[k["id"]]["score"]:  # a term in three languages is still one candidate
                label = k["label"] if k["source"] != "schema" or k["lang"] == "en" else f"{k['id']} ({k['text'].split(',')[0]})"
                best[k["id"]] = {"id": k["id"], "label": label, "source": k["source"], "score": round(score),
                                 **({"via": f"{via} = {query}"} if via else {})}
    return sorted(best.values(), key=lambda c: (-c["score"], c["id"]))[:SHOWN]


# --- Saved queue -------------------------------------------------------------
def _file(pid: str):
    return config.REVIEWS / f"{pid}_concepts.json"


def _well_formed(c) -> bool:
    return (isinstance(c, dict) and c.get("verdict") in VERDICTS and isinstance(c.get("term"), str)
            and isinstance(c.get("candidates"), list) and (c.get("target") is None or isinstance(c["target"], str)))


def load(pid: str) -> dict[str, dict]:
    path = _file(pid)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict) and all(_well_formed(c) for c in data.values())
    except (OSError, ValueError, AssertionError) as e:
        raise pipeline.PipelineError(f"The saved concepts are damaged: reviews/{pid}_concepts.json") from e
    return data


def save(pid: str, queue: dict[str, dict]) -> None:
    path = _file(pid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def propose(pid: str, term: str, quote: str, document: str) -> dict[str, dict]:
    """Queue a term that the participant or the notes use, with the passage it comes from."""
    term, quote = term.strip(), quote.strip()
    if not term or len(term) > MAX_TERM:
        raise ValueError(f"Give a term of 1 to {MAX_TERM} characters.")
    sources = pipeline.load(pid, pipeline.available(pid)[-1])["sources"]
    if document not in sources or not quote or not st.quote_found(quote, sources[document]):
        raise ValueError("That quote is not in the document.")
    cid = hashlib.sha1(f"{term.lower()}|{document}|{st.normalise(quote)}".encode("utf-8")).hexdigest()[:12]
    queue = load(pid)
    if cid not in queue:
        queue = {**queue, cid: {"term": term, "quote": quote, "document": document, "candidates": candidates(term),
                                "verdict": "pending", "target": None, "date": date.today().isoformat()}}
        save(pid, queue)
    return queue


def decide(pid: str, cid: str, verdict: str, target: str | None = None) -> dict[str, dict]:
    """map: the term means an existing class or value. child: a new subclass to discuss in Protégé. reject."""
    queue = load(pid)
    if cid not in queue:
        raise KeyError(cid)
    if verdict not in VERDICTS:
        raise ValueError(f"The decision must be one of: {', '.join(VERDICTS)}.")
    known = {k["id"] for k in labels()}
    if verdict in ("map", "child") and target not in known:
        raise ValueError("Choose a class or value that the ontology knows.")
    if verdict == "child" and target in {k["id"] for k in labels() if k["source"] == "value"}:
        raise ValueError("A new class can only sit under a class, not under a value.")
    queue = {**queue, cid: {**queue[cid], "verdict": verdict, "target": target if verdict in ("map", "child") else None,
                            "date": date.today().isoformat()}}
    save(pid, queue)
    return queue


def counts(pid: str) -> dict[str, int]:
    queue = load(pid).values()
    return {v: sum(c["verdict"] == v for c in queue) for v in VERDICTS}


def listing(pid: str) -> dict:
    return {"concepts": [{"id": k, **c} for k, c in load(pid).items()], "counts": counts(pid)}


def export(pid: str) -> str:
    """Proposed new subclasses, for a person to add in Protégé."""
    by_id = {k["id"]: k for k in labels()}
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["term", "parent_id", "parent_label", "parent_source", "document", "quote", "date"])
    for c in load(pid).values():
        if c["verdict"] == "child":
            p = by_id.get(c["target"], {})
            w.writerow(map(_cell, [c["term"], c["target"], p.get("label", ""), p.get("source", ""),
                                   c["document"], c["quote"], c["date"]]))
    return "﻿" + out.getvalue()
