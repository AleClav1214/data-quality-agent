"""API key and model settings shared by scripts/run_all.py and app.py.

The key is only ever read from the environment (or a git-ignored .env
file). Nothing here prints it or returns it.
"""

from __future__ import annotations

import os
from pathlib import Path

DEV_MODEL = "claude-haiku-5-5"  # cheap model for development and the app
PLACEHOLDER_KEYS = {"your-key-here", "your-api-key", "sk-ant-..."}


def load_dotenv(path: Path) -> None:
    """Read KEY=VALUE lines from .env into the environment without
    overriding variables that are already set. Values are never printed."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def api_key_problem(env: dict) -> str | None:
    key = env.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return "ANTHROPIC_API_KEY is not set."
    if key in PLACEHOLDER_KEYS or key.lower().startswith("your"):
        return "ANTHROPIC_API_KEY still has the placeholder value from .env.example."
    return None
