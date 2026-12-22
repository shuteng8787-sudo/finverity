import { Actor } from "apify";

await Actor.init();

const input = (await Actor.getInput()) ?? {};
const source = String(input.source ?? "all").toLowerCase();
const snapshotUrl =
  input.snapshotUrl || "https://shuteng8787-sudo.github.io/finverity/b2/data/filings_latest.json";

const res = await fetch(snapshotUrl, { headers: { "User-Agent": "FinVerity-ApifyActor/0.1" } });
if (!res.ok) throw new Error(`HTTP ${res.status}`);
const data = await res.json();

const out = [];
if (source === "all" || source === "hkex") {
  for (const r of data.hkex_filings ?? []) out.push({ venue: "HKEX", ...r, snapshot_sha256: data.snapshot_sha256 });
}
if (source === "all" || source === "sec") {
  for (const c of data.sec_form4_clusters ?? []) out.push({ venue: "SEC_EDGAR", ...c, snapshot_sha256: data.snapshot_sha256 });
}
await Actor.pushData(out);
await Actor.exit();
