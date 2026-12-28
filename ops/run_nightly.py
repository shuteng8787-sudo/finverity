"""FinVerity (02 · #04–#07) Nightly Pipeline Orchestrator (01:00-03:15 hard-stop)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

OPS_DIR = Path(__file__).resolve().parent
ROOT_DIR = OPS_DIR.parent
CONFIG_FILE = OPS_DIR / "config.json"
ENV_FILE = ROOT_DIR / ".env"
REPORTS_DIR = ROOT_DIR / "reports"
NIGHTLY_DIR = REPORTS_DIR / "nightly"
METRICS_FILE = REPORTS_DIR / "metrics.jsonl"


def _load_proxy_env() -> dict[str, str]:
    env = dict(os.environ)
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            key = k.strip()
            if key in ("HTTP_PROXY", "HTTPS_PROXY") and key not in env:
                env[key] = v.strip().strip('"').strip("'")
    return env


def _hm(s: str) -> int:
    h, m = s.split(":", 1)
    return int(h) * 60 + int(m)


sys.path.insert(0, str(ROOT_DIR.parent / "ops"))
import pipeline_guard as pg  # noqa: E402


def check_deadline(start_mono: float, cfg: dict[str, Any], enforce_window: bool, now_dt: datetime | None = None) -> str | None:
    reason, _ = pg.check_deadline_remaining(start_mono, cfg, enforce_window, now_dt=now_dt)
    return reason


def run_step(name: str, cmd: list[str], timeout_sec: int, max_retries: int, cwd: Path, env: dict[str, str] | None = None) -> dict[str, Any]:
    t0 = time.monotonic()
    last = None
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_sec)
            last = proc
            if proc.returncode == 0:
                return {"name": name, "ok": True, "attempts": attempts, "duration_sec": round(time.monotonic() - t0, 2), "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        except subprocess.TimeoutExpired:
            return {"name": name, "ok": False, "attempts": attempts, "duration_sec": round(time.monotonic() - t0, 2), "stdout": "", "stderr": f"Timeout after {timeout_sec}s"}
        if attempt < max_retries:
            time.sleep(2)
    return {"name": name, "ok": False, "attempts": attempts, "duration_sec": round(time.monotonic() - t0, 2), "stdout": (last.stdout or "").strip() if last else "", "stderr": (last.stderr or "").strip() if last else ""}


def _parse_json(text: str) -> dict[str, Any]:
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--enforce-window", action="store_true")
    args = parser.parse_args()

    NIGHTLY_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    limits = cfg.get("limits", {})
    timeouts = limits.get("step_timeouts_seconds", {})
    max_retries = int(limits.get("max_retries", 2))
    py = sys.executable
    step_env = _load_proxy_env()

    plan = [
        ("b1_audit", [py, str(ROOT_DIR / "b1-prediction-risk" / "auditor.py")], ROOT_DIR / "b1-prediction-risk", max_retries),
        ("b1_test", [py, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "b1-prediction-risk" / "tests"), "-v"], ROOT_DIR, 0),
        ("b2_collect", [py, str(ROOT_DIR / "b2-crossborder-filings" / "collector.py")], ROOT_DIR / "b2-crossborder-filings", max_retries),
        ("b2_test", [py, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "b2-crossborder-filings" / "tests"), "-v"], ROOT_DIR, 0),
        ("b3_forecast", [py, str(ROOT_DIR / "b3-forecasting-bot" / "forecaster.py")], ROOT_DIR / "b3-forecasting-bot", max_retries),
        ("b3_test", [py, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "b3-forecasting-bot" / "tests"), "-v"], ROOT_DIR, 0),
        ("b4_oracle", [py, str(ROOT_DIR / "b4-defi-risk-oracle" / "oracle.py")], ROOT_DIR / "b4-defi-risk-oracle", max_retries),
        ("b4_test", [py, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "b4-defi-risk-oracle" / "tests"), "-v"], ROOT_DIR, 0),
        ("edge_worker_test", ["node", "--test", str(ROOT_DIR / "edge-worker" / "test" / "worker.test.js")], ROOT_DIR / "edge-worker", 0),
        ("build_site", [py, str(ROOT_DIR / "ops" / "build_site.py")], ROOT_DIR, 0),
        ("publish_if_enabled", [py, str(ROOT_DIR / "ops" / "publish.py")], ROOT_DIR, 0),
    ]

    t_start = time.monotonic()
    started_at = pg.now_shanghai().strftime("%Y-%m-%d %H:%M:%S")
    date_str = pg.now_shanghai().strftime("%Y-%m-%d")

    run_mode = pg.compute_run_mode(args.enforce_window)
    results, stop_reason, batch_id = pg.execute_gated_plan(
        plan, timeouts, cfg, args.enforce_window, step_env, repo_root=ROOT_DIR
    )
    publish_state = pg.extract_publish_state(results)

    finished_at = pg.now_shanghai().strftime("%Y-%m-%d %H:%M:%S")
    total_sec = round(time.monotonic() - t_start, 2)
    b1 = _parse_json(next((r["stdout"] for r in results if r["name"] == "b1_audit" and r.get("ok")), ""))
    b2 = _parse_json(next((r["stdout"] for r in results if r["name"] == "b2_collect" and r.get("ok")), ""))
    b3 = _parse_json(next((r["stdout"] for r in results if r["name"] == "b3_forecast" and r.get("ok")), ""))
    b4 = _parse_json(next((r["stdout"] for r in results if r["name"] == "b4_oracle" and r.get("ok")), ""))

    all_ok = (stop_reason is None) and all(r.get("ok") for r in results)
    status = stop_reason if stop_reason else ("OK" if all_ok else "PARTIAL_OR_FAILED")
    row = {
        "date": date_str,
        "batch_id": batch_id,
        "run_mode": run_mode,
        "publish_state": publish_state,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_sec": total_sec,
        "status": status,
        "steps_ok": sum(1 for r in results if r.get("ok")),
        "steps_total": len(results),
        "b1_audited": b1.get("total_audited", 0),
        "b1_high_risk": b1.get("high_risk_count", 0),
        "b2_hkex": b2.get("hkex_count", 0),
        "b2_sec_total": b2.get("sec_form4_total", 0),
        "b3_commits": b3.get("ledger_total", 0),
        "b4_stables": b4.get("stablecoins", 0),
        "b4_depeg_alerts": b4.get("depeg_alerts", 0),
        "b4_apy_spikes": b4.get("apy_spikes", 0),
    }
    with METRICS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

    lines = [
        f"# FinVerity（02 · #04–#07）夜间运行日报（{date_str}）",
        "",
        f"- **运行状态**：`{status}`（耗时 `{total_sec}s`，`{row['steps_ok']} / {row['steps_total']}` PASS）",
        f"- **时间红线**：`enforce_window={args.enforce_window}`（`01:00` 启动 / `03:15` 硬停线）",
        "",
        "## 四路径核心指标",
        "",
        f"- **B1（预测市场排雷）**：审计 **{row['b1_audited']}** 个高交易量市场｜高风险（D/F）`{row['b1_high_risk']}` 个",
        f"- **B2（港美披露另类库）**：HKEX 披露 **{row['b2_hkex']}** 条｜SEC Form 4 窗口总计 **{row['b2_sec_total']}** 条",
        f"- **B3（预测校准账本）**：累计 SHA-256 承诺 **{row['b3_commits']}** 条（Metaculus 适配器待填 Token）",
        f"- **B4（DeFi 风险 Oracle）**：稳定币 **{row['b4_stables']}** 个｜脱锚预警（C/F）`{row['b4_depeg_alerts']}`｜异常高息池 `{row['b4_apy_spikes']}`",
        "",
        "| 步骤 | 结果 | 重试 | 耗时(s) | 备注 |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in results:
        if r.get("skipped"):
            lines.append(f"| `{r['name']}` | SKIPPED | 0 | 0 | `{r.get('reason')}` |")
        else:
            note = (r.get("stderr") or "").splitlines()[-1][:80] if not r.get("ok") else "ok"
            lines.append(f"| `{r['name']}` | {'PASS' if r.get('ok') else 'FAIL'} | {r.get('attempts')} | {r.get('duration_sec')} | {note} |")

    report_path = NIGHTLY_DIR / f"{date_str}.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({**row, "report_path": str(report_path)}, ensure_ascii=False, indent=2))
    return 0 if (all_ok or stop_reason is not None) else 1


if __name__ == "__main__":
    raise SystemExit(main())
