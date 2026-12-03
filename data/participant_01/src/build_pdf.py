"""Make questionnaire.pdf from answers.json (fictional participant).

It copies the look of a Google Forms print: page header with date, footer with
address and "Page x sur y". The host's real form address, email and author
name are left out on purpose.
Run: python data/participant_01/src/build_pdf.py
"""
import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TITLE = "Protocole N.I.T.R.A. - Questionnaire exploratoire Phase 1"
STAMP = "05/10/2026 08:30"
URL = "https://forms.example.org/demo-fictive/viewform"


class NumberedCanvas(Canvas):
    """Waits until the end so the footer can show the total page count."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages = []

    def showPage(self):
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        for state in self._pages:
            self.__dict__.update(state)
            self.setFont("Helvetica", 8)
            self.drawString(28, A4[1] - 24, f"{TITLE} {STAMP}")
            self.drawString(28, 18, f"{URL} Page {self._pageNumber} sur {len(self._pages)}")
            super().showPage()
        super().save()


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> None:
    template = json.loads((ROOT / "backend/ingest/template.json").read_text(encoding="utf-8"))
    answers = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
    base = dict(fontName="Helvetica", fontSize=10, leading=14)
    title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=10)
    section = ParagraphStyle("s", fontName="Helvetica-Bold", fontSize=14, leading=18,
                             textColor=HexColor("#3b1a8f"), spaceBefore=10, spaceAfter=8)
    question = ParagraphStyle("q", **{**base, "fontName": "Helvetica-Bold"})
    small = ParagraphStyle("h", **{**base, "fontSize": 8, "leading": 11}, textColor=HexColor("#666666"))
    answer = ParagraphStyle("a", **base, leftIndent=8)

    flow = [
        Paragraph(TITLE, title),
        Paragraph("Document FICTIF créé pour une démonstration. Aucune donnée réelle.", small),
    ]
    for sec in template["sections"]:
        if not sec["title"].startswith("0."):
            flow.append(Paragraph(esc(sec["title"]), section))
        for q in sec["questions"]:
            star = " *" if q["required"] else ""
            top = [Spacer(1, 8), Paragraph(esc(q["heading"]) + star, question)]
            top += [Paragraph(esc(h), small) for h in q["help"]]
            flow.append(KeepTogether(top + [Paragraph(esc(answers[q["id"]]), answer)]))

    SimpleDocTemplate(
        str(HERE.parent / "questionnaire.pdf"), pagesize=A4, topMargin=44, bottomMargin=40,
        leftMargin=40, rightMargin=40, title=TITLE, author="Fictional demo data",
    ).build(flow, canvasmaker=NumberedCanvas)
    print("wrote questionnaire.pdf")


if __name__ == "__main__":
    main()
