"""FinVerity B3: Verifiable Base-Rate Forecasting Calibration Engine & Ledger.

Zero external dependencies (pure Python 3.14 stdlib).
Outputs:
  - data/forecasts_latest.json     (calibrated forecasts + rolling Brier score summary)
  - data/calibration_ledger.jsonl  (append-only SHA-256 commitment ledger)
  - site/index.html                (public verifiable calibration dashboard)
"""

from __future__ import annotations

import hashlib
import html
import json
import sys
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


def compute_brier_score(pairs: list[tuple[float, float]]) -> float | None:
    """Compute mean Brier score over (forecast_prob, outcome_0_or_1) pairs."""
    if not pairs:
        return None
    return round(sum((p - y) ** 2 for p, y in pairs) / len(pairs), 6)


def calibrate_probability(
    market_prob: float,
    volume_24h_usd: float,
    days_to_close: int | None = None,
) -> tuple[float, str]:
    """Apply conservative base-rate shrinkage to dampen crowd overconfidence."""
    p = max(0.01, min(0.99, float(market_prob)))
    # Higher liquidity -> smaller shrinkage; longer horizon -> slightly stronger shrinkage
    shrink = 0.06
    if volume_24h_usd < 5_000:
        shrink += 0.08
    elif volume_24h_usd < 25_000:
        shrink += 0.04
    if days_to_close is not None and days_to_close > 90:
        shrink += 0.05
    elif days_to_close is not None and days_to_close > 30:
        shrink += 0.02
    shrink = min(0.25, shrink)
    calibrated = p * (1.0 - shrink) + 0.5 * shrink
    calibrated = round(max(0.01, min(0.99, calibrated)), 4)
    rationale = (
        f"Market anchor {p:.3f}; liquidity=${volume_24h_usd:,.0f}; "
        f"horizon={days_to_close if days_to_close is not None else 'n/a'}d; "
        f"shrinkage={shrink:.2f} toward 0.50 base-rate prior -> {calibrated:.3f}."
    )
    return calibrated, rationale


def commitment_hash(date_str: str, market_id: str, prob: float, rationale: str) -> str:
    payload = f"{date_str}|{market_id}|{prob:.4f}|{rationale}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _days_until(end_date: str, today: datetime) -> int | None:
    if not end_date or len(end_date) < 10:
        return None
    try:
        dt = datetime.strptime(end_date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return max(0, (dt - today).days)
    except ValueError:
        return None


def _load_existing_ledger(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def render_html(snapshot: dict[str, Any]) -> str:
    rows = "\n".join(
        f"<tr>"
        f"<td>{html.escape(f['question'][:85])}</td>"
        f"<td class='num'>{f['market_prob']*100:.1f}%</td>"
        f"<td class='num'><strong>{f['calibrated_prob']*100:.1f}%</strong></td>"
        f"<td><code>{html.escape(f['commitment_sha256'][:12])}</code></td>"
        f"<td>{html.escape(f['end_date'] or '-')}</td>"
        f"</tr>"
        for f in snapshot["forecasts"][:50]
    )
    brier_text = f"{snapshot['rolling_brier_score']:.4f}" if snapshot["rolling_brier_score"] is not None else "Pending resolutions"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinVerity B3 — Verifiable AI Forecasting Calibration Ledger</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1120px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
  .meta {{ color: #4b5563; font-size: .88rem; margin-bottom: 1rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.06); font-size: .84rem; }}
  th, td {{ padding: .5rem .65rem; border-bottom: 1px solid #e5e7eb; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  a {{ color: #0f766e; text-decoration: none; }}
</style>
</head>
<body>
<p><a href="../">&larr; Back to FinVerity</a></p>
<h1>B3 — Verifiable Forecasting Calibration Ledger</h1>
<p class="meta">Updated: <code>{html.escape(snapshot['generated_at'])}</code> · Active Forecasts: <strong>{snapshot['today_count']}</strong> · Total Ledger Commitments: <strong>{snapshot['ledger_total']}</strong> · Resolved: <strong>{snapshot['resolved_count']}</strong> · Rolling Brier Score: <strong>{brier_text}</strong></p>
<p class="meta">Append-only SHA-256 commitments (informational calibration research only; Metaculus adapter ready in dry-run until token configured).</p>
<table>
  <thead><tr><th>Question</th><th class="num">Market Prior</th><th class="num">Calibrated Prob</th><th>SHA-256 Commit</th><th>End Date</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
</body>
</html>
"""


def build_forecast_record(
    market: dict[str, Any],
    date_str: str,
    now_iso: str,
    today_dt: datetime,
    existing_by_key: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    """Return (record, is_new_commit). Reuses immutable same-day ledger commitment if already written."""
    mid = str(market["id"])
    key = f"{date_str}|{mid}"
    prev = existing_by_key.get(key)
    if prev:
        return {
            **prev,
            "committed_at": prev.get("committed_at") or prev.get("generated_at") or now_iso,
            "latest_market_prob": float(market["yes_prob"]),
            "commitment_status": "immutable_committed",
        }, False
    days = _days_until(str(market.get("end_date", "")), today_dt)
    cal_p, rationale = calibrate_probability(float(market["yes_prob"]), float(market.get("volume_24h_usd", 0.0)), days)
    chash = commitment_hash(date_str, mid, cal_p, rationale)
    rec = {
        "date": date_str,
        "generated_at": now_iso,
        "committed_at": now_iso,
        "market_id": mid,
        "question": str(market["question"]),
        "end_date": str(market.get("end_date", "")),
        "market_prob": float(market["yes_prob"]),
        "latest_market_prob": float(market["yes_prob"]),
        "calibrated_prob": cal_p,
        "rationale": rationale,
        "commitment_sha256": chash,
        "commitment_status": "immutable_committed",
        "resolved_outcome": None,
    }
    return rec, True


def run_forecaster(max_items: int = 25) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    b1_path = ROOT_DIR / "b1-prediction-risk" / "data" / "markets_risk.json"
    if not b1_path.exists():
        raise FileNotFoundError(f"B1 snapshot missing: {b1_path}")
    b1_data = json.loads(b1_path.read_text(encoding="utf-8"))

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    date_cst = now.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    ledger_path = DATA_DIR / "calibration_ledger.jsonl"
    existing = _load_existing_ledger(ledger_path)
    existing_by_key: dict[str, dict[str, Any]] = {}
    for r in existing:
        k = f"{r.get('date')}|{r.get('market_id')}"
        if k not in existing_by_key:
            existing_by_key[k] = r

    today_forecasts: list[dict[str, Any]] = []
    new_rows: list[dict[str, Any]] = []

    for m in b1_data.get("markets", []):
        if m.get("yes_prob") is None or m.get("grade") == "F":
            continue
        rec, is_new = build_forecast_record(m, date_str, now_iso, now, existing_by_key)
        today_forecasts.append(rec)
        if is_new:
            existing_by_key[f"{date_str}|{rec['market_id']}"] = rec
            new_rows.append(rec)
        if len(today_forecasts) >= max_items:
            break

    if new_rows:
        with ledger_path.open("a", encoding="utf-8") as f:
            for r in new_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    all_rows = existing + new_rows
    resolved_pairs = [
        (float(r["calibrated_prob"]), float(r["resolved_outcome"]))
        for r in all_rows
        if r.get("resolved_outcome") in (0, 1, 0.0, 1.0)
    ]
    brier = compute_brier_score(resolved_pairs)

    snapshot = {
        "schema_version": "finverity-b3-v1",
        "generated_at": now_iso,
        "date_cst": date_cst,
        "metaculus_mode": "dry_run_ready",
        "today_count": len(today_forecasts),
        "new_commitments": len(new_rows),
        "ledger_total": len(all_rows),
        "resolved_count": len(resolved_pairs),
        "rolling_brier_score": brier,
        "forecasts": today_forecasts,
    }
    (DATA_DIR / "forecasts_latest.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render_html(snapshot), encoding="utf-8")

    return {
        "ok": True,
        "today_count": len(today_forecasts),
        "new_commitments": len(new_rows),
        "ledger_total": len(all_rows),
        "resolved_count": len(resolved_pairs),
    }


if __name__ == "__main__":
    print(json.dumps(run_forecaster(), ensure_ascii=False, indent=2))
