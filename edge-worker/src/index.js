/**
 * FinVerity Unified Edge API (Cloudflare Workers Free Tier, <2ms CPU target).
 * Serves precomputed B1-B4 financial snapshots with optional x402 Base USDC gate.
 */

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "Access-Control-Allow-Origin": "*",
      ...extraHeaders,
    },
  });
}

function checkX402Gate(request, env) {
  if (env.X402_ENABLED !== "true" || !env.X402_PAY_TO) {
    return null;
  }
  if (!request.headers.get("X-PAYMENT")) {
    return jsonResponse(
      {
        error: "payment_required",
        protocol: "x402",
        network: env.X402_NETWORK || "base",
        asset: "USDC",
        price_usd: env.X402_PRICE_USD || "0.01",
        pay_to: env.X402_PAY_TO,
        hint: "Retry with a valid X-PAYMENT proof header or read the free GitHub Pages snapshot.",
      },
      402,
      { "X-Payment-Required": "x402" }
    );
  }
  return null;
}

async function loadJson(baseUrl, relPath) {
  const upstream = await fetch(`${baseUrl}${relPath}`, { cf: { cacheTtl: 600 } });
  if (!upstream.ok) {
    return { error: jsonResponse({ ok: false, error: `Upstream HTTP ${upstream.status}` }, 502) };
  }
  return { data: await upstream.json() };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    const base = String(env.BASE_SNAPSHOT_URL || "").replace(/\/+$/, "");

    if (path === "/" || path === "/v1/health") {
      return jsonResponse({
        ok: true,
        service: "finverity-api",
        x402_enabled: env.X402_ENABLED === "true",
        disclaimer: "Informational data & structural risk analytics only — not investment advice.",
        routes: ["/v1/health", "/v1/b1/markets", "/v1/b2/filings", "/v1/b3/forecasts", "/v1/b4/defi-risk"],
      });
    }

    const gated = checkX402Gate(request, env);
    if (gated) return gated;

    if (path === "/v1/b1/markets") {
      const { data, error } = await loadJson(base, "/b1/data/markets_risk.json");
      if (error) return error;
      const grade = url.searchParams.get("grade")?.trim().toUpperCase();
      const q = url.searchParams.get("q")?.trim().toLowerCase();
      let items = Array.isArray(data.markets) ? data.markets : [];
      if (grade) items = items.filter((m) => String(m.grade || "").toUpperCase() === grade);
      if (q) items = items.filter((m) => String(m.question || "").toLowerCase().includes(q));
      return jsonResponse({ generated_at: data.generated_at, count: items.length, markets: items });
    }

    if (path === "/v1/b2/filings") {
      const { data, error } = await loadJson(base, "/b2/data/filings_latest.json");
      if (error) return error;
      const source = url.searchParams.get("source")?.trim().toLowerCase() || "all";
      const out = { generated_at: data.generated_at, snapshot_sha256: data.snapshot_sha256 };
      if (source === "all" || source === "hkex") out.hkex_filings = data.hkex_filings ?? [];
      if (source === "all" || source === "sec") out.sec_form4_clusters = data.sec_form4_clusters ?? [];
      return jsonResponse(out);
    }

    if (path === "/v1/b3/forecasts") {
      const { data, error } = await loadJson(base, "/b3/data/forecasts_latest.json");
      if (error) return error;
      return jsonResponse(data);
    }

    if (path === "/v1/b4/defi-risk") {
      const { data, error } = await loadJson(base, "/b4/data/defi_risk.json");
      if (error) return error;
      const grade = url.searchParams.get("grade")?.trim().toUpperCase();
      const stablecoins = grade
        ? (data.stablecoins ?? []).filter((s) => String(s.peg_grade || "").toUpperCase() === grade)
        : (data.stablecoins ?? []);
      return jsonResponse({
        generated_at: data.generated_at,
        depeg_alerts_count: data.depeg_alerts_count,
        stablecoins,
        lending_protocols: data.lending_protocols ?? [],
        stablecoin_apy_spikes: data.stablecoin_apy_spikes ?? [],
      });
    }

    return jsonResponse({ ok: false, error: "not_found" }, 404);
  },
};
