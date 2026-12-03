"""List the required-question headings found in the blank questionnaire.

Helps check that backend/ingest/template.json covers every question.
Run: python scripts/list_headings.py
"""
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")

pdf = next((ROOT / "inputs").glob("*N.I.T.R.A*.pdf"))
NOISE = re.compile(
    r"^(Protocole N\.I\.T\.R\.A\. - Questionnaire exploratoire Phase 1 \d|https?://|\* Indique)"
)
lines = []
with pdfplumber.open(pdf) as doc:
    for page in doc.pages:
        for line in (page.extract_text() or "").split("\n"):
            if not NOISE.match(line):
                lines.append(line.strip())
for i, line in enumerate(lines):
    if re.match(r"^[1-4]\. [A-ZÉ]", line):
        print(f"\n## {line}")
    elif line.endswith("*"):
        print("-", line)
print("\ntotal starred lines:", sum(l.endswith("*") for l in lines))
