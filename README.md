# FinVerity

[![FinVerity CI](https://github.com/shuteng8787-sudo/finverity/actions/workflows/ci.yml/badge.svg)](https://github.com/shuteng8787-sudo/finverity/actions/workflows/ci.yml)
[![Live Portal](https://img.shields.io/badge/Live_Portal-GitHub_Pages-0f766e)](https://shuteng8787-sudo.github.io/finverity/)
[![Release](https://img.shields.io/github/v/release/shuteng8787-sudo/finverity)](https://github.com/shuteng8787-sudo/finverity/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Open-source, provenance-hashed financial intelligence & risk-calibration infrastructure for both **human researchers** and **autonomous AI agents**.

- **Live Portal:** <https://shuteng8787-sudo.github.io/finverity/>
- **Edge API Template (`x402`-ready):** `edge-worker/` (`https://finverity-api.veritylab.workers.dev/v1/health`)

> **Disclaimer:** FinVerity provides objective regulatory filings, deterministic rule-risk audits, structural DeFi health metrics, and SHA-256 committed probability calibration snapshots strictly for informational and research purposes. Nothing published here constitutes investment, legal, or financial advice.

## What It Answers

- **Which high-volume prediction markets carry ambiguous resolution phrasing or UMA dispute risk?** → Deterministic 0–100 rule-risk audits ([`/b1/`](https://shuteng8787-sudo.github.io/finverity/b1/)).
- **What HKEXnews disclosures and US SEC EDGAR Form 4 clusters appeared today?** → Point-in-time SHA-256 stamped filing snapshots ([`/b2/`](https://shuteng8787-sudo.github.io/finverity/b2/)).
- **How well do base-rate-anchored forecasts perform over time?** → Append-only SHA-256 committed probability ledger & rolling Brier scores ([`/b3/`](https://shuteng8787-sudo.github.io/finverity/b3/)).
- **Are major USD stablecoins or DeFi lending pools showing peg deviation or abnormal APY spikes?** → DeFiLlama public feed monitoring ([`/b4/`](https://shuteng8787-sudo.github.io/finverity/b4/)).

## 30-Second Local Check (Zero External Dependencies)

```bash
# Inspect the latest live rule-risk snapshot directly
curl -s https://shuteng8787-sudo.github.io/finverity/b1/data/markets_risk.json | python -m json.tool

# Or clone and verify all deterministic unit tests locally
git clone --depth 1 https://github.com/shuteng8787-sudo/finverity.git && cd finverity
python -m unittest discover -s b1-prediction-risk/tests -v
```

## Four Pillars

| Pillar | Directory | Live View | What It Provides |
| :--- | :--- | :--- | :--- |
| **B1. Prediction Market Rule-Risk Radar** | `b1-prediction-risk/` | [/b1/](https://shuteng8787-sudo.github.io/finverity/b1/) | Audits high-volume Polymarket event descriptions for ambiguous resolution phrasing, missing primary sources, timestamp gaps, and UMA dispute risk (0–100 safety score). |
| **B2. Cross-Border Filings (HKEX + SEC)** | `b2-crossborder-filings/` | [/b2/](https://shuteng8787-sudo.github.io/finverity/b2/) | Point-in-time (SHA-256 stamped) public disclosures from HKEXnews (buyback/disclosure returns & insider filings) and SEC EDGAR Form 4 issuer clusters. Includes HTTP-only Apify Actor template. |
| **B3. Verifiable Forecasting Ledger** | `b3-forecasting-bot/` | [/b3/](https://shuteng8787-sudo.github.io/finverity/b3/) | Base-rate anchored, crowd-shrinkage probability commitments logged append-only with SHA-256 hashes and rolling Brier score tracking, plus a dry-run-ready Metaculus bot adapter. |
| **B4. DeFi Risk & Depeg Oracle** | `b4-defi-risk-oracle/` | [/b4/](https://shuteng8787-sudo.github.io/finverity/b4/) | Monitors USD stablecoin peg deviation (bps) and major DeFi lending protocols (TVL drain stress + abnormal stablecoin APY spikes) via DeFiLlama public feeds. |

## Edge API Endpoints

- `GET /v1/health` — status & route index
- `GET /v1/b1/markets?grade=C&q=fed` — prediction market resolution-risk lookup
- `GET /v1/b2/filings?source=hkex` — latest HKEXnews & SEC Form 4 cluster snapshot
- `GET /v1/b3/forecasts` — latest SHA-256 committed forecast ledger
- `GET /v1/b4/defi-risk?grade=F` — stablecoin depeg & lending stress snapshot

## Quick Start

```bash
python -m unittest discover -s b1-prediction-risk/tests -v
python -m unittest discover -s b2-crossborder-filings/tests -v
python -m unittest discover -s b3-forecasting-bot/tests -v
python -m unittest discover -s b4-defi-risk-oracle/tests -v
node --test edge-worker/test/worker.test.js

python ops/build_site.py
```

## License

[MIT](LICENSE)
