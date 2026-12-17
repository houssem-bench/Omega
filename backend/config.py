"""Settings from .env, plus the folders the app uses."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
PROMPTS = ROOT / "prompts"
CACHE = ROOT / "cache"          # saved Claude answers, kept with the project
RUNTIME = ROOT / "runtime"      # what the running app writes; safe to delete
REVIEWS = ROOT / "reviews"      # practitioner decisions; kept across rebuilds


def get(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def api_key() -> str:
    return get("ANTHROPIC_API_KEY")


def model() -> str:
    return get("LLM_MODEL", "claude-opus-5-5")


def live_first() -> bool:
    return get("LLM_MODE", "cache_first") == "live_first"
