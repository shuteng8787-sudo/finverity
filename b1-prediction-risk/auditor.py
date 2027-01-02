"""FinVerity B1: Prediction Market Resolution-Risk & UMA Ambiguity Auditor.

Zero external dependencies (pure Python 3.14 stdlib).
Outputs:
  - data/markets_risk.json  (deterministic rule-risk scores & evidence snippets)
  - site/index.html         (filterable risk radar with optional affiliate ref links)
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
SITE_DIR = BASE_DIR / "site"
USER_AGENT = "FinVerity-RuleAuditor/0.1 (+https://github.com/shuteng8787-sudo/finverity)"

AMBIGUOUS_PATTERNS = [
    ("AMBIGUOUS_REPORTING", 20, re.compile(r"\b(?:widely\s+reported|consensus\s+of\s+credible\s+reporting|credible\s+reports?|major\s+media\s+outlets?)\b", re.I)),
    ("DISCRETIONARY_CLAUSE", 22, re.compile(r"\b(?:sole\s+discretion|at\s+(?:its|our)\s+discretion|determined\s+by\s+(?:the\s+)?committee|generally\s+accepted)\b", re.I)),
    ("VAGUE_THRESHOLD", 15, re.compile(r"\b(?:approximately|roughly|about\s+the\s+same|de\s+facto|effectively\s+announced)\b", re.I)),
    ("SUBJECTIVE_EVENT", 12, re.compile(r"\b(?:publicly\s+confirmed\s+by\s+any|rumored|expected\s+to\s+be|meaningful\s+progress)\b", re.I)),
]

URL_RE = re.compile(r"https?://[^\s)\]>]+", re.I)
TIMESTAMP_RE = re.compile(r"\b(?:UTC|ET|EST|EDT|GMT|\d{1,2}:\d{2})\b", re.I)
NUMERIC_CLAIM_RE = re.compile(r"(?:(?<!\w)\$[\d,.]+|\b\d+(?:\.\d+)?%|\b\d+\s*(?:bps|billion|million|trillion)\b)", re.I)
ROUNDING_RE = re.compile(r"\b(?:round(?:ed|ing)?|nearest|strictly\s+(?:greater|less)|inclusive|exceeds?|at\s+least|or\s+higher|or\s+lower)\b", re.I)

# Keep catalog focused on economics, finance, tech, crypto, markets, and objective events
SKIP_KEYWORDS_RE = re.compile(r"\b(?:xi\s+jinping|ccp|taiwan\s+invad|assassinat|coup\s+in)\b", re.I)


def _load_env_ref() -> str:
    ref = os.environ.get("POLYMARKET_AFFILIATE_REF", "").strip()
    if ref:
        return ref
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("POLYMARKET_AFFILIATE_REF="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _parse_yes_prob(market: dict[str, Any]) -> float | None:
    prices = market.get("outcomePrices")
    if isinstance(prices, str):
        try:
            prices = json.loads(prices)
        except json.JSONDecodeError:
            return None
    if isinstance(prices, list) and prices:
        try:
            p = float(prices[0])
            if 0.0 <= p <= 1.0:
                return round(p, 4)
        except (TypeError, ValueError):
            return None
    return None


def audit_market_rules(market: dict[str, Any], affiliate_ref: str = "") -> dict[str, Any]:
    """Deterministically score a single prediction market's resolution clarity (0-100)."""
    mid = str(market.get("id", "")).strip()
    question = str(market.get("question", "")).strip()
    slug = str(market.get("slug", "")).strip()
    desc = str(market.get("description", "")).strip()
    res_source = str(market.get("resolutionSource", "")).strip()
    end_date = str(market.get("endDate", "") or market.get("endDateIso", "")).strip()

    try:
        volume_24h = float(market.get("volume24hr") or 0.0)
    except (TypeError, ValueError):
        volume_24h = 0.0
    try:
        volume_total = float(market.get("volumeNum") or market.get("volume") or 0.0)
    except (TypeError, ValueError):
        volume_total = 0.0

    score = 100
    flags: list[dict[str, str]] = []
    combined_text = f"{question}\n{desc}"

    for code, penalty, pattern in AMBIGUOUS_PATTERNS:
        m = pattern.search(desc)
        if m:
            score -= penalty
            snippet = desc[max(0, m.start() - 25) : m.end() + 35].replace("\n", " ")
            flags.append({"code": code, "severity": "high" if penalty >= 20 else "medium", "evidence": snippet.strip()})

    has_source_url = bool(URL_RE.search(res_source) or URL_RE.search(desc))
    if not has_source_url:
        score -= 18
        flags.append({"code": "MISSING_PRIMARY_URL", "severity": "medium", "evidence": "No explicit http(s) primary resolution source URL cited."})

    if not TIMESTAMP_RE.search(desc):
        score -= 10
        flags.append({"code": "MISSING_TIMEZONE_CUTOFF", "severity": "low", "evidence": "No explicit UTC/ET/GMT or HH:MM cutoff specified in rules."})

    if NUMERIC_CLAIM_RE.search(question) and not ROUNDING_RE.search(desc):
        score -= 10
        flags.append({"code": "NUMERIC_BOUNDARY_GAP", "severity": "medium", "evidence": "Numeric threshold in question lacks explicit rounding/tie-break wording."})

    if volume_total >= 1_000_000 and any(f["severity"] == "high" for f in flags):
        score -= 10
        flags.append({"code": "HIGH_STAKES_DISPUTE_EXPOSURE", "severity": "high", "evidence": f"Volume ${volume_total:,.0f} combined with ambiguous resolution language."})

    score = max(0, min(100, score))
    if score >= 85:
        grade, dispute_risk = "A", "low"
    elif score >= 70:
        grade, dispute_risk = "B", "low"
    elif score >= 55:
        grade, dispute_risk = "C", "medium"
    elif score >= 40:
        grade, dispute_risk = "D", "high"
    else:
        grade, dispute_risk = "F", "high"

    market_url = f"https://polymarket.com/event/{slug}" if slug else "https://polymarket.com"
    if affiliate_ref and slug:
        sep = "&" if "?" in market_url else "?"
        market_url = f"{market_url}{sep}r={affiliate_ref}"

    rule_sha256 = hashlib.sha256(f"{question}|{desc}|{res_source}".encode("utf-8")).hexdigest()

    return {
        "id": mid,
        "slug": slug,
        "question": question,
        "end_date": end_date[:10] if end_date else "",
        "yes_prob": _parse_yes_prob(market),
        "volume_24h_usd": round(volume_24h, 2),
        "volume_total_usd": round(volume_total, 2),
        "safety_score": score,
        "grade": grade,
        "dispute_risk": dispute_risk,
        "flags_count": len(flags),
        "flags": flags,
        "rule_sha256": rule_sha256,
        "url": market_url,
    }


def fetch_polymarket_markets(limit: int = 100) -> list[dict[str, Any]]:
    url = f"https://gamma-api.polymarket.com/markets?active=true&closed=false&order=volume24hr&ascending=false&limit={limit}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, list) else []
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("Failed to fetch Polymarket Gamma API")


def render_html(snapshot: dict[str, Any]) -> str:
    rows = []
    for m in snapshot["markets"][:80]:
        flag_codes = ", ".join(f["code"] for f in m["flags"][:3]) or "clean"
        prob_str = f"{m['yes_prob']*100:.1f}%" if m["yes_prob"] is not None else "-"
        rows.append(
            f"<tr>"
            f"<td><a href='{html.escape(m['url'])}' target='_blank' rel='noopener'>{html.escape(m['question'][:90])}</a></td>"
            f"<td class='num'>{prob_str}</td>"
            f"<td class='num'>${m['volume_24h_usd']:,.0f}</td>"
            f"<td><strong>{m['grade']}</strong> ({m['safety_score']})</td>"
            f"<td>{html.escape(m['dispute_risk'])}</td>"
            f"<td><code>{html.escape(flag_codes)}</code></td>"
            f"</tr>"
        )
    rows_html = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinVerity B1 — Prediction Market Resolution-Risk Radar</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1180px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
  .meta {{ color: #4b5563; font-size: .88rem; margin-bottom: 1rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.06); font-size: .84rem; }}
  th, td {{ padding: .5rem .65rem; border-bottom: 1px solid #e5e7eb; text-align: left; vertical-align: top; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  a {{ color: #0f766e; text-decoration: none; }}
</style>
</head>
<body>
<p><a href="../">&larr; Back to FinVerity</a></p>
<h1>B1 — Prediction Market Resolution-Risk Radar</h1>
<p class="meta">Updated: <code>{html.escape(snapshot['generated_at'])}</code> · Audited: <strong>{snapshot['total_audited']}</strong> · Elevated Risk (D/F): <strong>{snapshot['high_risk_count']}</strong> · Clean/Grade A: <strong>{snapshot['grade_a_count']}</strong></p>
<p class="meta">Deterministic rule-text audit only (not investment advice). Machine JSON: <code>data/markets_risk.json</code></p>
<table>
  <thead><tr><th>Market Question</th><th class="num">Yes Prob</th><th class="num">24h Vol</th><th>Safety Grade</th><th>Dispute Risk</th><th>Rule Flags</th></tr></thead>
  <tbody>
{rows_html}
  </tbody>
</table>
</body>
</html>
"""


def run_auditor(limit: int = 100) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    ref = _load_env_ref()

    raw_markets = fetch_polymarket_markets(limit=limit)
    audited: list[dict[str, Any]] = []
    for m in raw_markets:
        q = str(m.get("question", ""))
        if not q or SKIP_KEYWORDS_RE.search(q):
            continue
        audited.append(audit_market_rules(m, affiliate_ref=ref))
        if len(audited) >= 80:
            break

    # Sort highest volume first, surfacing risky high-liquidity traps quickly
    audited.sort(key=lambda x: (-x["volume_24h_usd"], x["safety_score"]))
    high_risk = sum(1 for x in audited if x["grade"] in ("D", "F"))
    grade_a = sum(1 for x in audited if x["grade"] == "A")
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    date_cst = now_utc.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

    snapshot = {
        "schema_version": "finverity-b1-v1",
        "generated_at": now_iso,
        "date_cst": date_cst,
        "source": "https://gamma-api.polymarket.com/markets",
        "total_audited": len(audited),
        "grade_a_count": grade_a,
        "high_risk_count": high_risk,
        "markets": audited,
    }
    (DATA_DIR / "markets_risk.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render_html(snapshot), encoding="utf-8")

    return {
        "ok": True,
        "total_audited": len(audited),
        "grade_a_count": grade_a,
        "high_risk_count": high_risk,
    }


if __name__ == "__main__":
    print(json.dumps(run_auditor(), ensure_ascii=False, indent=2))
