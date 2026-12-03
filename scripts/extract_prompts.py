"""Copy the host's five prompts out of the Word file, word for word.

Run: python scripts/extract_prompts.py
Only the "PROMPT n ..." title lines are left out, because they are labels.
The script then rebuilds the document from the five files and stops if
anything differs from the Word file.
"""
import re
import sys
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
NAMES = {1: "p1_initial", 2: "p2_points", 3: "p3_participant", 4: "p4_update", 5: "p5_session"}


def find_docx() -> Path:
    hits = sorted((ROOT / "inputs").glob("PROMPTS*CARTO*.docx"))
    if not hits:
        sys.exit("No PROMPTS CARTO .docx found in inputs/")
    return hits[0]


def main() -> None:
    lines = "\n".join(p.text for p in Document(str(find_docx())).paragraphs).split("\n")
    blocks: dict[int, list[str]] = {}
    current = None
    for line in lines:
        m = re.match(r"^\s*PROMPT (\d)\b", line)
        if m:
            current = int(m.group(1))
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
        elif line.strip():
            sys.exit(f"Text found before the first prompt: {line!r}")
    if sorted(blocks) != [1, 2, 3, 4, 5]:
        sys.exit(f"Expected prompts 1 to 5, found {sorted(blocks)}")

    out = ROOT / "prompts"
    out.mkdir(exist_ok=True)
    for n, body in blocks.items():
        text = "\n".join(body).strip("\n") + "\n"
        (out / f"{NAMES[n]}.md").write_text(text, encoding="utf-8", newline="\n")

    # Check: same non-empty lines, in the same order, as the Word file.
    original = [l for l in lines if l.strip() and not re.match(r"^\s*PROMPT \d\b", l)]
    copied = [
        l
        for n in sorted(NAMES)
        for l in (out / f"{NAMES[n]}.md").read_text(encoding="utf-8").split("\n")
        if l.strip()
    ]
    if original != copied:
        sys.exit("The copies differ from the Word file")
    print(f"OK: 5 prompts copied, {len(copied)} lines match the Word file exactly")


if __name__ == "__main__":
    main()
