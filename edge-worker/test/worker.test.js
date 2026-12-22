import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const BASE_ENV = { BASE_SNAPSHOT_URL: "https://example.test", X402_ENABLED: "false", X402_PAY_TO: "" };

const FIXTURES = {
  "/b1/data/markets_risk.json": { generated_at: "t", markets: [{ id: "1", question: "Fed cut?", grade: "A" }, { id: "2", question: "Fuzzy?", grade: "F" }] },
  "/b2/data/filings_latest.json": { generated_at: "t", snapshot_sha256: "abc", hkex_filings: [{ stock_code: "00700" }], sec_form4_clusters: [{ issuer: "Acme" }] },
  "/b3/data/forecasts_latest.json": { generated_at: "t", today_count: 1, forecasts: [] },
  "/b4/data/defi_risk.json": { generated_at: "t", depeg_alerts_count: 1, stablecoins: [{ symbol: "USDT", peg_grade: "A+" }, { symbol: "BAD", peg_grade: "F" }], lending_protocols: [], stablecoin_apy_spikes: [] },
};

const origFetch = globalThis.fetch;
test.beforeEach(() => {
  globalThis.fetch = async (url) => {
    const p = new URL(url).pathname;
    return new Response(JSON.stringify(FIXTURES[p] ?? {}), { status: FIXTURES[p] ? 200 : 404 });
  };
});
test.after(() => {
  globalThis.fetch = origFetch;
});

test("health route", async () => {
  const r = await worker.fetch(new Request("https://api.test/v1/health"), BASE_ENV);
  assert.equal(r.status, 200);
  const d = await r.json();
  assert.equal(d.service, "finverity-api");
});

test("b1/b2/b3/b4 routes filter properly", async () => {
  const d1 = await (await worker.fetch(new Request("https://api.test/v1/b1/markets?grade=F"), BASE_ENV)).json();
  assert.equal(d1.count, 1);

  const d2 = await (await worker.fetch(new Request("https://api.test/v1/b2/filings?source=hkex"), BASE_ENV)).json();
  assert.equal(d2.hkex_filings.length, 1);
  assert.equal(d2.sec_form4_clusters, undefined);

  const d4 = await (await worker.fetch(new Request("https://api.test/v1/b4/defi-risk?grade=F"), BASE_ENV)).json();
  assert.equal(d4.stablecoins.length, 1);
  assert.equal(d4.stablecoins[0].symbol, "BAD");
});

test("x402 gate returns HTTP 402", async () => {
  const env = { ...BASE_ENV, X402_ENABLED: "true", X402_PAY_TO: "0x000000000000000000000000000000000000dEaD" };
  const r = await worker.fetch(new Request("https://api.test/v1/b4/defi-risk"), env);
  assert.equal(r.status, 402);
});
