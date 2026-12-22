"""FinVerity unified static site builder for GitHub Pages."""

from __future__ import annotations

import html
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist-site"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _copy(src: Path, dst: Path) -> None:
    if src.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _render_home(b1: dict[str, Any], b2: dict[str, Any], b3: dict[str, Any], b4: dict[str, Any], built_at: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinVerity — Financial Risk &amp; Ground-Truth Intelligence</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1080px; margin: 2.5rem auto; padding: 0 1.25rem; color: #111827; background: #f9fafb; line-height: 1.55; }}
  h1 {{ font-size: 1.9rem; margin-bottom: .3rem; }}
  .sub {{ color: #4b5563; margin-top: 0; margin-bottom: 1.75rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 1.15rem; box-shadow: 0 1px 2px rgba(0,0,0,.04); }}
  .card h2 {{ font-size: 1.05rem; margin-top: 0; }}
  .stat {{ font-size: 1.4rem; font-weight: 700; color: #0f766e; margin: .35rem 0; }}
  .meta {{ font-size: .83rem; color: #6b7280; }}
  a.btn {{ display: inline-block; margin-top: .65rem; padding: .42rem .75rem; background: #111827; color: #fff; text-decoration: none; border-radius: 6px; font-size: .85rem; }}
  footer {{ margin-top: 2.25rem; font-size: .82rem; color: #6b7280; border-top: 1px solid #e5e7eb; padding-top: 1rem; }}
</style>
</head>
<body>
<h1>FinVerity</h1>
<p class="sub">Open-source, provenance-hashed financial risk analytics &amp; regulatory data for humans and AI agents. <em>Informational only — not investment advice.</em></p>

<div class="grid">
  <section class="card">
    <h2>B1. Rule-Risk Radar</h2>
    <div class="stat">{b1.get('total_audited', 0)} Markets</div>
    <p class="meta">Elevated dispute risk (D/F): <strong>{b1.get('high_risk_count', 0)}</strong> · Clean (A): {b1.get('grade_a_count', 0)}</p>
    <a class="btn" href="./b1/">Open B1</a>
  </section>
  <section class="card">
    <h2>B2. HKEX + SEC Filings</h2>
    <div class="stat">{b2.get('hkex_count', 0)} HK / {b2.get('sec_form4_total', 0)} US</div>
    <p class="meta">HKEX buyback/return: <strong>{b2.get('hkex_buyback_count', 0)}</strong> · SEC clusters: {b2.get('sec_clusters_count', 0)}</p>
    <a class="btn" href="./b2/">Open B2</a>
  </section>
  <section class="card">
    <h2>B3. Forecast Ledger</h2>
    <div class="stat">{b3.get('ledger_total', 0)} Commits</div>
    <p class="meta">Active today: <strong>{b3.get('today_count', 0)}</strong> · Resolved: {b3.get('resolved_count', 0)}</p>
    <a class="btn" href="./b3/">Open B3</a>
  </section>
  <section class="card">
    <h2>B4. DeFi Risk Oracle</h2>
    <div class="stat">{b4.get('stablecoins_count', 0)} Stables</div>
    <p class="meta">Depeg alerts (C/F): <strong>{b4.get('depeg_alerts_count', 0)}</strong> · APY spikes: {b4.get('apy_spikes_count', 0)}</p>
    <a class="btn" href="./b4/">Open B4</a>
  </section>
</div>

<footer>
  Edge API: <a href="https://finverity-api.veritylab.workers.dev/v1/health"><code>finverity-api.veritylab.workers.dev</code></a> · Built at <code>{html.escape(built_at)}</code> · MIT License
</footer>
</body>
</html>
"""


def build_all() -> dict[str, Any]:
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")

    b1 = _read_json(ROOT_DIR / "b1-prediction-risk" / "data" / "markets_risk.json")
    b2 = _read_json(ROOT_DIR / "b2-crossborder-filings" / "data" / "filings_latest.json")
    b3 = _read_json(ROOT_DIR / "b3-forecasting-bot" / "data" / "forecasts_latest.json")
    b4 = _read_json(ROOT_DIR / "b4-defi-risk-oracle" / "data" / "defi_risk.json")

    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (DIST_DIR / "index.html").write_text(_render_home(b1, b2, b3, b4, built_at), encoding="utf-8")

    for sub, src_dir, fname in [
        ("b1", ROOT_DIR / "b1-prediction-risk", "markets_risk.json"),
        ("b2", ROOT_DIR / "b2-crossborder-filings", "filings_latest.json"),
        ("b3", ROOT_DIR / "b3-forecasting-bot", "forecasts_latest.json"),
        ("b4", ROOT_DIR / "b4-defi-risk-oracle", "defi_risk.json"),
    ]:
        _copy(src_dir / "site" / "index.html", DIST_DIR / sub / "index.html")
        _copy(src_dir / "data" / fname, DIST_DIR / sub / "data" / fname)

    return {
        "ok": True,
        "built_at": built_at,
        "b1_markets": b1.get("total_audited", 0),
        "b2_hkex": b2.get("hkex_count", 0),
        "b2_sec_total": b2.get("sec_form4_total", 0),
        "b3_commits": b3.get("ledger_total", 0),
        "b4_stables": b4.get("stablecoins_count", 0),
    }


if __name__ == "__main__":
    print(json.dumps(build_all(), ensure_ascii=False, indent=2))
