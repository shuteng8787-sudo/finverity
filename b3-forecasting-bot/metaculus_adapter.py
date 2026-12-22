"""Ready-to-activate Metaculus FutureEval / MiniBench bot submission adapter.

Reads METACULUS_TOKEN from environment or D:\\金融B计划\\.env.
Operates strictly in dry-run mode until a real token is supplied.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent


def load_token() -> str:
    tok = os.environ.get("METACULUS_TOKEN", "").strip()
    if tok:
        return tok
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("METACULUS_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def submit_forecast(question_id: int, probability: float, comment: str) -> dict[str, Any]:
    token = load_token()
    p = max(0.01, min(0.99, round(float(probability), 4)))
    if not token:
        return {"ok": True, "mode": "dry_run", "question_id": question_id, "probability": p, "reason": "METACULUS_TOKEN not set"}

    url = f"https://www.metaculus.com/api2/questions/{question_id}/predict/"
    body = json.dumps({"prediction": p}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Authorization": f"Token {token}", "Content-Type": "application/json", "User-Agent": "FinVerityBot/0.1"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return {"ok": True, "mode": "live", "status": resp.status, "question_id": question_id, "probability": p}
