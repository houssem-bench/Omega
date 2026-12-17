"""Tests run with no API key and in a temporary folder, so the demo is untouched."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import config, pipeline  # noqa: E402


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    """Initial map, session 2, then session 3 added the way the live demo adds it."""
    mp = pytest.MonkeyPatch()
    mp.setenv("ANTHROPIC_API_KEY", "")
    mp.setenv("LLM_MODE", "cache_first")
    mp.setattr(config, "RUNTIME", tmp_path_factory.mktemp("runtime"))
    # Fixed sample answers in their own folder: real answers can never break these tests.
    mp.setattr(config, "CACHE", tmp_path_factory.mktemp("cache"))
    mp.syspath_prepend(str(ROOT / "scripts"))
    import make_samples
    make_samples.main()
    pid = pipeline.PARTICIPANT
    pipeline.precompute(pid)
    before = {s: pipeline.load(pid, s) for s in pipeline.available(pid)}
    after = pipeline.add_session(pid, pipeline.read(pipeline.folder(pid) / "session_03.md"))
    yield {**before, "session_03": after}
    mp.undo()


@pytest.fixture(autouse=True)
def no_saved_reviews(tmp_path, monkeypatch):
    """Tests never read or write the real review decisions."""
    monkeypatch.setattr(config, "REVIEWS", tmp_path / "reviews")
