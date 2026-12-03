"""Prepare the demo. Run: make precompute"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from backend import pipeline  # noqa: E402
from backend.llm.client import LLMError  # noqa: E402


def show(e: dict) -> None:
    if e["type"] == "progress":
        print(f"\r  {e['step']}: {e['chars']} characters", end="", flush=True)
    elif e["type"] == "done":
        print(f"\r  {'ok  ' if e['ok'] else 'FAIL'} {e['step']:<24} {e['badge']:<7} {e['ms'] / 1000:.1f}s")


try:
    pipeline.precompute(pipeline.PARTICIPANT, show)
except (LLMError, pipeline.PipelineError) as e:
    sys.exit(f"\nStopped: {e}")
for s in pipeline.available(pipeline.PARTICIPANT):
    print(s, "index", pipeline.load(pipeline.PARTICIPANT, s)["analysis"]["index"])
