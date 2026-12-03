"""Read a filled N.I.T.R.A. questionnaire PDF into section -> question -> answer.

The template's headings are looked up in order in the PDF text. Whatever sits
between one question (heading + small print) and the next is the answer.
Spaces, line breaks and apostrophe shapes are ignored while matching, because
the PDF wraps lines in places the template does not.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TEMPLATE = Path(__file__).with_name("template.json")
# Page furniture that Google Forms adds when a form is printed.
NOISE = re.compile(
    r"^(Protocole N\.I\.T\.R\.A\. - Questionnaire exploratoire Phase 1\s+\d{2}/\d{2}/\d{4}.*"
    r"|https?://\S+.*|Page \d+ sur \d+|\* Indique une question obligatoire"
    r"|\S+@\S+ Changer de compte|Votre réponse|Votre adresse e-mail)$"
)


class ParseError(ValueError):
    """The PDF could not be matched to the questionnaire template."""


def extract_text(path: str | Path) -> str:
    """Text of the PDF: pdfplumber first, pypdf if that fails."""
    try:
        import pdfplumber

        with pdfplumber.open(path) as doc:
            return "\n".join(page.extract_text() or "" for page in doc.pages)
    except Exception:
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def clean(text: str) -> str:
    """Drop page headers and footers, and make apostrophes uniform."""
    lines = [l.strip() for l in text.replace("’", "'").split("\n")]
    return "\n".join(l for l in lines if l and not NOISE.match(l))


def _squash(text: str) -> tuple[str, list[int]]:
    """Text without spaces, plus where each kept character came from."""
    kept = [(c, i) for i, c in enumerate(text.replace("’", "'")) if not c.isspace()]
    return "".join(c for c, _ in kept), [i for _, i in kept]


def parse_text(raw: str) -> dict:
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    text = clean(raw)
    flat, where = _squash(text)
    questions = [(s["title"], q) for s in template["sections"] for q in s["questions"]]

    # Pass 1: find each heading in order. The star marks a required question,
    # so an answer that happens to repeat a heading's words is not mistaken.
    spans, pos, missing = [], 0, []
    for _, q in questions:
        needle = _squash(q["heading"])[0] + ("*" if q["required"] else "")
        at = flat.find(needle, pos)
        if at < 0:
            missing.append(q["heading"])
            spans.append(None)
            continue
        end = at + len(needle)
        for line in q["help"]:
            h = _squash(line)[0]
            if flat.startswith(h, end):
                end += len(h)
        spans.append((at, end))
        pos = end

    # Pass 2: the answer runs to the next heading, minus any section title.
    titles = [_squash(s["title"])[0] for s in template["sections"]]
    out = {s["title"]: {} for s in template["sections"]}
    for n, (title, q) in enumerate(questions):
        if spans[n] is None:
            continue
        stop = next((s[0] for s in spans[n + 1:] if s), len(flat))
        for t in titles:
            cut = flat.rfind(t, spans[n][1], stop)
            if cut >= 0 and cut + len(t) == stop:
                stop = cut
        start = spans[n][1]
        answer = text[where[start]: where[stop - 1] + 1] if stop > start else ""
        out[title][q["heading"]] = re.sub(r"\s+", " ", answer).strip()
    if len(missing) == len(questions):
        raise ParseError("None of the questionnaire's questions were found in this PDF")
    return {"sections": out, "missing": missing}


def parse_pdf(path: str | Path) -> dict:
    return parse_text(extract_text(path))


def as_text(parsed: dict) -> str:
    """Flat text of the questionnaire, for the prompts and quote checks."""
    parts = []
    for title, qs in parsed["sections"].items():
        parts.append(f"## {title}")
        parts += [f"Q : {q}\nR : {a}" for q, a in qs.items()]
    return "\n\n".join(parts)
