"""FinVerity B4: DeFi Stablecoin Depeg & Lending Stress Risk Oracle.

Zero external dependencies (pure Python 3.14 stdlib).
Sources: DeFiLlama public stablecoins, protocols, and yields APIs.
Outputs:
  - data/defi_risk.json   (stablecoin peg bps deviations + lending TVL stress + APY spike alerts)
  - site/index.html       (objective risk oracle dashboard)
"""

from __future__ import annotations

import html
import json
import os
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
DATA_DIR = BASE_DIR / "data"
SITE_DIR = BASE_DIR / "site"
USER_AGENT = "FinVerity-DeFiOracle/0.1 (+https://github.com/shuteng8787-sudo/finverity)"

TRACKED_LENDING = {"aave-v3", "morpho", "morpho-blue", "compound-v3", "spark", "kamino-lend", "venus-core-pool", "euler-v2", "justlend"}


def peg_grade(deviation_bps: float) -> str:
    if deviation_bps < 15:
        return "A+"
    if deviation_bps < 35:
        return "A"
    if deviation_bps < 75:
        return "B"
    if deviation_bps < 150:
        return "C"
    return "F"


def normalize_stablecoins(pegged_assets: list[dict[str, Any]], top_n: int = 20) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for asset in pegged_assets:
        if asset.get("pegType") != "peggedUSD":
            continue
        circ = ((asset.get("circulating") or {}).get("peggedUSD")) or 0.0
        price = asset.get("price")
        if not isinstance(circ, (int, float)) or circ <= 0:
            continue
        p: float | None = None
        if price is not None:
            try:
                cand = float(price)
                if cand > 0:
                    p = cand
            except (TypeError, ValueError):
                p = None
        if p is None:
            dev_bps: float | None = None
            grade = "UNKNOWN"
            price_out: float | None = None
        else:
            dev_bps = round(abs(p - 1.0) * 10_000, 2)
            grade = peg_grade(dev_bps)
            price_out = round(p, 5)
        rows.append(
            {
                "symbol": str(asset.get("symbol", "")),
                "name": str(asset.get("name", "")),
                "mechanism": str(asset.get("pegMechanism", "")),
                "circulating_usd": round(float(circ), 2),
                "price_usd": price_out,
                "deviation_bps": dev_bps,
                "peg_grade": grade,
            }
        )
    rows.sort(key=lambda r: -r["circulating_usd"])
    return rows[:top_n]


def normalize_lending_protocols(protocols: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in protocols:
        slug = str(p.get("slug", "")).lower()
        cat = str(p.get("category", "")).lower()
        if slug not in TRACKED_LENDING and not (cat == "lending" and float(p.get("tvl") or 0) >= 500_000_000):
            continue
        tvl = float(p.get("tvl") or 0.0)
        c1d = float(p.get("change_1d") or 0.0)
        c7d = float(p.get("change_7d") or 0.0)
        stress = 100
        if c1d < -10:
            stress -= 35
        elif c1d < -5:
            stress -= 18
        if c7d < -20:
            stress -= 35
        elif c7d < -10:
            stress -= 15
        stress = max(0, min(100, stress))
        rows.append(
            {
                "slug": slug,
                "name": str(p.get("name", "")),
                "tvl_usd": round(tvl, 2),
                "change_1d_pct": round(c1d, 2),
                "change_7d_pct": round(c7d, 2),
                "health_score": stress,
            }
        )
    rows.sort(key=lambda r: -r["tvl_usd"])
    return rows[:20]


def detect_yield_spikes(pools: list[dict[str, Any]], min_tvl: float = 1_000_000, apy_threshold: float = 20.0) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for pool in pools:
        if not pool.get("stablecoin"):
            continue
        tvl = float(pool.get("tvlUsd") or 0.0)
        apy = float(pool.get("apy") or 0.0)
        if tvl >= min_tvl and apy >= apy_threshold:
            alerts.append(
                {
                    "project": str(pool.get("project", "")),
                    "chain": str(pool.get("chain", "")),
                    "symbol": str(pool.get("symbol", "")),
                    "tvl_usd": round(tvl, 2),
                    "apy_pct": round(apy, 2),
                }
            )
    alerts.sort(key=lambda a: -a["apy_pct"])
    return alerts[:20]


def _fetch_json(url: str, timeout: int = 20) -> Any:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    openers: list[urllib.request.OpenerDirector] = []
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))

    for attempt in range(3):
        for op in openers:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with op.open(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
                continue
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}")


def _fmt_price(val: float | None) -> str:
    return "N/A (Unknown)" if val is None else f"${val:.4f}"


def _fmt_bps(val: float | None) -> str:
    return "Unknown" if val is None else f"{val:.1f} bps"


def render_html(snapshot: dict[str, Any]) -> str:
    st_rows = "\n".join(
        f"<tr><td><strong>{html.escape(s['symbol'])}</strong></td>"
        f"<td>{html.escape(s['name'])}</td>"
        f"<td class='num'>${s['circulating_usd']/1e9:.2f}B</td>"
        f"<td class='num'>{_fmt_price(s['price_usd'])}</td>"
        f"<td class='num'>{_fmt_bps(s['deviation_bps'])}</td>"
        f"<td><strong>{html.escape(s['peg_grade'])}</strong></td></tr>"
        for s in snapshot["stablecoins"]
    )
    ld_rows = "\n".join(
        f"<tr><td>{html.escape(l['name'])}</td>"
        f"<td class='num'>${l['tvl_usd']/1e9:.2f}B</td>"
        f"<td class='num'>{l['change_1d_pct']:+.2f}%</td>"
        f"<td class='num'>{l['change_7d_pct']:+.2f}%</td>"
        f"<td class='num'><strong>{l['health_score']}</strong></td></tr>"
        for l in snapshot["lending_protocols"]
    )
    sp_rows = "\n".join(
        f"<tr><td>{html.escape(a['project'])}</td><td>{html.escape(a['chain'])}</td><td>{html.escape(a['symbol'])}</td>"
        f"<td class='num'>${a['tvl_usd']/1e6:.1f}M</td><td class='num'>{a['apy_pct']:.2f}%</td></tr>"
        for a in snapshot["stablecoin_apy_spikes"][:15]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinVerity B4 — DeFi Depeg &amp; Lending Risk Oracle</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1120px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
  h2 {{ font-size: 1.15rem; margin-top: 1.75rem; }}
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
<h1>B4 — DeFi Stablecoin Depeg &amp; Lending Stress Oracle</h1>
<p class="meta">Updated: <code>{html.escape(snapshot['generated_at'])}</code> · Stablecoins: <strong>{len(snapshot['stablecoins'])}</strong> (Depeg alerts C/F: {snapshot['depeg_alerts_count']}) · Lending protocols: <strong>{len(snapshot['lending_protocols'])}</strong> · APY spikes (&ge;20%): <strong>{len(snapshot['stablecoin_apy_spikes'])}</strong></p>

<h2>USD Stablecoin Peg Health</h2>
<table><thead><tr><th>Symbol</th><th>Name</th><th class="num">Supply</th><th class="num">Price</th><th class="num">Deviation</th><th>Grade</th></tr></thead><tbody>{st_rows}</tbody></table>

<h2>Major DeFi Lending TVL Stress</h2>
<table><thead><tr><th>Protocol</th><th class="num">TVL</th><th class="num">1d Change</th><th class="num">7d Change</th><th class="num">Health Score</th></tr></thead><tbody>{ld_rows}</tbody></table>

<h2>Stablecoin Pool APY Spikes (&ge;$1M TVL, &ge;20% APY)</h2>
<table><thead><tr><th>Project</th><th>Chain</th><th>Symbol</th><th class="num">TVL</th><th class="num">APY</th></tr></thead><tbody>{sp_rows}</tbody></table>
</body>
</html>
"""


def run_oracle() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    st_raw = _fetch_json("https://stablecoins.llama.fi/stablecoins?includePrices=true")
    pr_raw = _fetch_json("https://api.llama.fi/protocols")
    yd_raw = _fetch_json("https://yields.llama.fi/pools")

    stablecoins = normalize_stablecoins(st_raw.get("peggedAssets", []))
    lending = normalize_lending_protocols(pr_raw if isinstance(pr_raw, list) else [])
    spikes = detect_yield_spikes(yd_raw.get("data", []) if isinstance(yd_raw, dict) else [])
    depeg_alerts = sum(1 for s in stablecoins if s["peg_grade"] in ("C", "F"))

    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    date_cst = now_utc.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    snapshot = {
        "schema_version": "finverity-b4-v1",
        "generated_at": now_iso,
        "date_cst": date_cst,
        "depeg_alerts_count": depeg_alerts,
        "stablecoins_count": len(stablecoins),
        "lending_count": len(lending),
        "apy_spikes_count": len(spikes),
        "stablecoins": stablecoins,
        "lending_protocols": lending,
        "stablecoin_apy_spikes": spikes,
    }
    (DATA_DIR / "defi_risk.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render_html(snapshot), encoding="utf-8")

    return {
        "ok": True,
        "stablecoins": len(stablecoins),
        "depeg_alerts": depeg_alerts,
        "lending_protocols": len(lending),
        "apy_spikes": len(spikes),
    }


if __name__ == "__main__":
    print(json.dumps(run_oracle(), ensure_ascii=False, indent=2))
