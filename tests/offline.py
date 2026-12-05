"""Offline test setup. Import this before anything from api/ or src/.

- A dummy key is set *before* api.main runs load_dotenv(), and load_dotenv
  never overrides existing variables, so the developer's real .env key is
  never loaded into a test process.
- GROQ_BASE_URL points at an unroutable port: any call a test forgot to
  fake fails at once instead of reaching Groq.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["GROQ_API_KEY"] = "test-offline-not-a-key"
os.environ["GROQ_API_KEYS"] = "test-offline-not-a-key"
os.environ["GROQ_BASE_URL"] = "http://127.0.0.1:9"

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
