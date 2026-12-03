"""Build backend/ingest/template.json from the blank questionnaire.

The headings come from the PDF itself, so the reader and the filled copy use
the host's exact wording. Run: python scripts/build_template.py
"""
import json
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")

# One short id per question, in the order the form asks them.
IDS = """email contraindications
nom naissance statut enfants langue croyances drogues
symptomes_physiques diagnostics traitements etat_emotionnel humeur anxiete sommeil
cognition relations pensees profession sexualite mediter
pere mere ancien_souvenir impact_famille evenement passe_temps reves defis adultes
frustrations moi_enfant transition
desirs peurs soi connexions valeurs 24h bonheur attentes ajout pret""".split()

NOISE = re.compile(
    r"^(Protocole N\.I\.T\.R\.A\. - Questionnaire exploratoire Phase 1 \d{2}/|https?://"
    r"|\* Indique une question|\S+@\S+ Changer de compte)"
)
# Questions whose heading runs over several lines: text that ends the heading.
HEADING_ENDS = {
    "croyances": "philosophiques?",
    "diagnostics": "professionnel de santé?",
    "traitements": "thérapies,... ?",
    "pere": "yeux d'adulte.",
    "mere": "yeux d'adulte.",
    "ancien_souvenir": "aujourd'hui?",
    "impact_famille": "Pourquoi?",
    "evenement": "développement?",
    "passe_temps": "aujourd'hui?",
    "defis": "surmontés?",
    "adultes": "enfant ?",
    "moi_enfant": "diriez-vous?",
    "transition": "pour vous?",
    "pret": "actuels?",
}
OPTIONAL = "Si vous souhaitez ajouter quelque chose"


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip()


def main() -> None:
    pdf = next((ROOT / "inputs").glob("*N.I.T.R.A*.pdf"))
    lines = []
    with pdfplumber.open(pdf) as doc:
        for page in doc.pages:
            for raw in (page.extract_text() or "").split("\n"):
                if not NOISE.match(raw):
                    lines.append(norm(raw))

    sections = [{"title": "0. Avant de commencer", "questions": []}]
    ids = iter(IDS)
    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r"^[1-4]\. [A-ZÉ]", line):
            sections.append({"title": line, "questions": []})
        elif line.endswith("*") or line.startswith(OPTIONAL):
            qid = next(ids)
            required = line.endswith("*")
            heading = line.rstrip("* ").strip()
            end = HEADING_ENDS.get(qid) or (
                "valider le questionnaire." if not required else None
            )
            while end and not heading.endswith(end):
                i += 1
                heading += ("" if heading.endswith("-") else " ") + lines[i]
            # Small print under the heading, up to the answer box.
            help_lines = []
            while i + 1 < len(lines):
                nxt = lines[i + 1]
                if (
                    nxt in ("Votre réponse", "Votre adresse e-mail", "Oui", "Célibataire", "Français")
                    or nxt.endswith("*")
                    or re.match(r"^[1-4]\. [A-ZÉ]", nxt)
                    or nxt.startswith(OPTIONAL)
                ):
                    break
                i += 1
                help_lines.append(nxt)
            sections[-1]["questions"].append(
                {"id": qid, "heading": heading, "help": help_lines, "required": required}
            )
        i += 1

    left = list(ids)
    if left:
        sys.exit(f"Ids with no question in the PDF: {left}")
    out = ROOT / "backend/ingest/template.json"
    out.write_text(
        json.dumps({"sections": sections}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    for s in sections:
        print(f"\n## {s['title']} ({len(s['questions'])})")
        for q in s["questions"]:
            print(f"  {q['id']:<20} {q['heading'][:95]}")
    print("\ntotal:", sum(len(s["questions"]) for s in sections))


if __name__ == "__main__":
    main()
