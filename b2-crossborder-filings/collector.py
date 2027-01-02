"""FinVerity B2: Cross-Border HKEXnews + SEC EDGAR Point-in-Time Alternative Data Collector.

Zero external dependencies (pure Python 3.14 stdlib).
Outputs:
  - data/filings_latest.json   (normalized HKEX filings & SEC Form 4 issuer clusters)
  - data/pit_history.jsonl     (append-only SHA-256 stamped Point-in-Time history)
  - site/index.html            (objective regulatory disclosure dashboard)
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
import urllib.parse
import urllib.request
from collections import Counter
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
SEC_UA = "FinVerityResearch/0.1 (research@finverity.org)"
GEN_UA = "FinVerity-Filings/0.1 (+https://github.com/shuteng8787-sudo/finverity)"


def classify_hkex_filing(title: str, short_text: str) -> str:
    blob = f"{title} {short_text}".lower()
    if any(k in blob for k in ("buy-back", "buyback", "next day disclosure", "monthly return", "repurchase")):
        return "share_buyback_or_return"
    if any(k in blob for k in ("disclosure of interest", "substantial shareholder", "director", "sdi")):
        return "insider_or_equity"
    return "corporate_disclosure"


def normalize_hkex_records(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for it in raw_items:
        stock_code = " ".join(re.sub(r"<[^>]+>", " ", str(it.get("STOCK_CODE", ""))).split())
        stock_name = " ".join(re.sub(r"<[^>]+>", " ", str(it.get("STOCK_NAME", ""))).split())
        title = re.sub(r"<[^>]+>", " ", str(it.get("TITLE", ""))).strip()
        short_text = re.sub(r"<[^>]+>", " ", str(it.get("SHORT_TEXT", ""))).strip()
        dt_str = str(it.get("DATE_TIME", "")).strip()
        file_link = str(it.get("FILE_LINK", "")).strip()
        if file_link.startswith("/"):
            file_link = f"https://www1.hkexnews.hk{file_link}"
        category = classify_hkex_filing(title, short_text)
        sha = hashlib.sha256(f"{stock_code}|{dt_str}|{title}|{file_link}".encode("utf-8")).hexdigest()
        records.append(
            {
                "stock_code": stock_code,
                "stock_name": stock_name,
                "category": category,
                "title": title[:160],
                "published_hkt": dt_str,
                "url": file_link,
                "sha256": sha[:16],
            }
        )
    return records


def aggregate_sec_form4_clusters(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    issuer_counts: Counter[str] = Counter()
    latest_dates: dict[str, str] = {}
    sample_forms: dict[str, str] = {}
    for h in hits:
        src = h.get("_source") or {}
        names = src.get("display_names") or []
        file_date = str(src.get("file_date", "")).strip()
        form = str(src.get("form", "4")).strip()
        # In EFTS Form 4 search hits, usually [reporter, issuer] or [issuer]
        issuer = str(names[-1]).strip() if names else str(src.get("entity", "")).strip()
        if not issuer:
            continue
        issuer_counts[issuer] += 1
        if file_date > latest_dates.get(issuer, ""):
            latest_dates[issuer] = file_date
        sample_forms[issuer] = form

    clusters = [
        {
            "issuer": issuer,
            "form": sample_forms[issuer],
            "filing_count": count,
            "latest_file_date": latest_dates.get(issuer, ""),
        }
        for issuer, count in issuer_counts.most_common(40)
    ]
    return clusters


def _fetch_json(url: str, headers: dict[str, str], timeout: int = 18) -> Any:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    openers: list[urllib.request.OpenerDirector] = []
    if proxy:
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})))
    openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({})))

    for attempt in range(3):
        for op in openers:
            try:
                req = urllib.request.Request(url, headers=headers)
                with op.open(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
                continue
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}")


def fetch_hkex_recent(days: int = 3, row_range: int = 80) -> list[dict[str, Any]]:
    now_hkt = datetime.now(timezone(timedelta(hours=8)))
    from_dt = (now_hkt - timedelta(days=days)).strftime("%Y%m%d")
    to_dt = now_hkt.strftime("%Y%m%d")
    url = (
        "https://www1.hkexnews.hk/search/titleSearchServlet.do?"
        f"sortDir=0&sortByOptions=DateTime&category=0&market=SEHK&stockId=-1"
        f"&documentType=-1&fromDate={from_dt}&toDate={to_dt}&title=&searchType=0"
        f"&t1code=-2&t2Gcode=-2&t2code=-2&rowRange={row_range}&lang=E"
    )
    data = _fetch_json(url, {"User-Agent": GEN_UA, "Accept": "application/json"})
    raw_result = data.get("result", "[]")
    items = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    return normalize_hkex_records(items if isinstance(items, list) else [])


def fetch_sec_form4_recent(days: int = 4) -> tuple[int, list[dict[str, Any]]]:
    now_utc = datetime.now(timezone.utc)
    start_dt = (now_utc - timedelta(days=days)).strftime("%Y-%m-%d")
    end_dt = now_utc.strftime("%Y-%m-%d")
    url = f"https://efts.sec.gov/LATEST/search-index?forms=4&dateRange=custom&startdt={start_dt}&enddt={end_dt}&size=100"
    data = _fetch_json(url, {"User-Agent": SEC_UA, "Accept": "application/json"})
    total = int(((data.get("hits") or {}).get("total") or {}).get("value") or 0)
    hits = (data.get("hits") or {}).get("hits") or []
    return total, aggregate_sec_form4_clusters(hits)


def render_html(snapshot: dict[str, Any]) -> str:
    hkex_rows = "\n".join(
        f"<tr><td><code>{html.escape(r['stock_code'])}</code></td>"
        f"<td>{html.escape(r['stock_name'])}</td>"
        f"<td><code>{html.escape(r['category'])}</code></td>"
        f"<td><a href='{html.escape(r['url'])}' target='_blank' rel='noopener'>{html.escape(r['title'][:95])}</a></td>"
        f"<td>{html.escape(r['published_hkt'])}</td></tr>"
        for r in snapshot["hkex_filings"][:50]
    )
    sec_rows = "\n".join(
        f"<tr><td>{html.escape(c['issuer'][:90])}</td>"
        f"<td class='num'>{c['filing_count']}</td>"
        f"<td>{html.escape(c['latest_file_date'])}</td></tr>"
        for c in snapshot["sec_form4_clusters"][:30]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinVerity B2 — HKEX &amp; SEC EDGAR Point-in-Time Filings</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1180px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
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
<h1>B2 — Cross-Border Filings (HKEXnews + SEC EDGAR Form 4)</h1>
<p class="meta">Updated: <code>{html.escape(snapshot['generated_at'])}</code> · HKEX filings: <strong>{snapshot['hkex_count']}</strong> (buyback/return: {snapshot['hkex_buyback_count']}) · SEC Form 4 total hits (window): <strong>{snapshot['sec_form4_total']}</strong> · Provenance SHA-256: <code>{html.escape(snapshot['snapshot_sha256'][:16])}</code></p>
<p class="meta">Objective public disclosures only (not investment advice). Machine JSON: <code>data/filings_latest.json</code></p>
<p style="background:#f0fdfa;border:1px solid #99f6e4;padding:.6rem .85rem;border-radius:8px;font-size:.86rem;margin-bottom:1rem;"><strong>API / MCP Access (Free Open-Data Tier):</strong> Query cross-border HKEXnews &amp; SEC Form 4 samples in automated research pipelines &rarr; <a href="https://apify.com/veritydata/hkex-sec-filings-pit" target="_blank" rel="noopener"><strong>Open on Apify Store</strong></a></p>

<h2>HKEXnews Recent Disclosures</h2>
<table>
  <thead><tr><th>Code</th><th>Company</th><th>Category</th><th>Title</th><th>Published (HKT)</th></tr></thead>
  <tbody>{hkex_rows}</tbody>
</table>

<h2>SEC EDGAR Form 4 Insider Filing Clusters</h2>
<table>
  <thead><tr><th>Issuer</th><th class="num">Filings in Sample</th><th>Latest File Date</th></tr></thead>
  <tbody>{sec_rows}</tbody>
</table>
</body>
</html>
"""


def run_collector() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    hkex_filings: list[dict[str, Any]] = []
    sec_total = 0
    sec_clusters: list[dict[str, Any]] = []

    try:
        hkex_filings = fetch_hkex_recent()
    except Exception as exc:
        errors.append(f"hkex: {exc}")

    try:
        sec_total, sec_clusters = fetch_sec_form4_recent()
    except Exception as exc:
        errors.append(f"sec: {exc}")

    if not hkex_filings and not sec_clusters:
        raise RuntimeError(f"Both HKEX and SEC sources failed: {errors}")

    buyback_count = sum(1 for r in hkex_filings if r["category"] == "share_buyback_or_return")
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    date_cst = now_utc.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    payload_digest = hashlib.sha256(
        json.dumps({"hkex": hkex_filings, "sec": sec_clusters}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    snapshot = {
        "schema_version": "finverity-b2-v1",
        "generated_at": now_iso,
        "date_cst": date_cst,
        "snapshot_sha256": payload_digest,
        "hkex_count": len(hkex_filings),
        "hkex_buyback_count": buyback_count,
        "sec_form4_total": sec_total,
        "sec_clusters_count": len(sec_clusters),
        "errors": errors,
        "hkex_filings": hkex_filings,
        "sec_form4_clusters": sec_clusters,
    }
    (DATA_DIR / "filings_latest.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render_html(snapshot), encoding="utf-8")

    # Append-only Point-in-Time history index
    hist_path = DATA_DIR / "pit_history.jsonl"
    hist_row = {
        "date": now_utc.strftime("%Y-%m-%d"),
        "date_cst": date_cst,
        "generated_at": now_iso,
        "hkex_count": len(hkex_filings),
        "hkex_buyback_count": buyback_count,
        "sec_form4_total": sec_total,
        "snapshot_sha256": payload_digest,
    }
    with hist_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(hist_row, ensure_ascii=False) + "\n")

    return {
        "ok": True,
        "hkex_count": len(hkex_filings),
        "hkex_buyback_count": buyback_count,
        "sec_form4_total": sec_total,
        "sec_clusters_count": len(sec_clusters),
        "errors": errors,
    }


if __name__ == "__main__":
    print(json.dumps(run_collector(), ensure_ascii=False, indent=2))
