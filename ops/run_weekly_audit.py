"""FinVerity (02 · #04–#07) Weekly Audit."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
WEEKLY_DIR = ROOT_DIR / "reports" / "weekly"
METRICS_FILE = ROOT_DIR / "reports" / "metrics.jsonl"


def main() -> int:
    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    if METRICS_FILE.exists():
        for line in METRICS_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    recent = rows[-7:]
    latest = recent[-1] if recent else {}
    ok_runs = sum(1 for r in recent if r.get("status") == "OK")
    now = datetime.now(SHANGHAI_TZ)
    y, w, _ = now.isocalendar()
    week_id = f"{y}-W{w:02d}"

    lines = [
        f"# FinVerity（02 · #04–#07）周度复盘（{week_id}）",
        "",
        f"- **近 7 次运行**：正常完成 **{ok_runs} / {len(recent)}**｜累计记录 `{len(rows)}` 次",
        f"- **B1 市场覆盖**：`{latest.get('b1_audited', 0)}`（高风险 `{latest.get('b1_high_risk', 0)}`）",
        f"- **B2 跨境披露**：HKEX `{latest.get('b2_hkex', 0)}` 条 / SEC Form 4 `{latest.get('b2_sec_total', 0)}` 条",
        f"- **B3 校准账本**：累计 `{latest.get('b3_commits', 0)}` 条承诺",
        f"- **B4 DeFi 风险**：稳定币 `{latest.get('b4_stables', 0)}` 个 / 脱锚预警 `{latest.get('b4_depeg_alerts', 0)}`",
        "",
        "> 合宪说明：当前维持零本金免费公开积累不可倒推快照；未达 G2 门禁且未获董事长批准前，绝不开启收费或催办 KYC。",
    ]
    out = WEEKLY_DIR / f"{week_id}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "week": week_id, "report_path": str(out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
