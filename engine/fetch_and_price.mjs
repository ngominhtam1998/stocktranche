/**
 * Fetches live Base Mainnet B20 tokenized stocks & Chainlink NAV feeds,
 * prices flagship Senior/Junior Waterfall & Buffered Collar structured series,
 * and writes `web/data/mainnet_market.json` for read-only telemetry.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  PayoffMode,
  UNIT,
  multiplierToWad,
  priceToNav8,
  economicPrice,
  buildScenarioGrid,
  compareNaiveVsNormalized,
} from "./payoff.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const OUT_FILE = path.join(ROOT, "web", "data", "mainnet_market.json");

const BASE_MAINNET_RPCS = [
  "https://base-rpc.publicnode.com",
  "https://mainnet.base.org",
  "https://1rpc.io/base",
];
const BASE_MAINNET_RPC = BASE_MAINNET_RPCS[0];
const COINBASE_TOKENS_URL = "https://api.coinbase.com/v1/tokenized-stocks";
const COINBASE_FEEDS_URL = "https://api.coinbase.com/v1/tokenized-stocks/nav-feeds";

const FLAGSHIP_SYMBOLS = [
  "NVDAc",
  "SNDKc",
  "TSLAc",
  "MSFTc",
  "GOOGLc",
  "METAc",
  "ANTc",
  "SPCXc",
  "MSTRc",
  "INTCc",
  "CRCLc",
  "SANc",
  "PMc",
];

// Suggested structured-product term sheets per asset volatility tier
const SERIES_PRESETS = {
  NVDAc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 55, bufferBps: 1500, upsideCapBps: 1400, seniorSharePct: 55, tenorDays: 30, volTag: "AI Mega-Cap" },
  SNDKc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 65, bufferBps: 2000, upsideCapBps: 1600, seniorSharePct: 50, tenorDays: 30, volTag: "8.00x Live Split" },
  TSLAc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 75, bufferBps: 2000, upsideCapBps: 1800, seniorSharePct: 50, tenorDays: 30, volTag: "High-Beta Collar" },
  MSFTc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 45, bufferBps: 1200, upsideCapBps: 1000, seniorSharePct: 60, tenorDays: 30, volTag: "Defensive Yield" },
  GOOGLc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 50, bufferBps: 1500, upsideCapBps: 1200, seniorSharePct: 55, tenorDays: 30, volTag: "Dividend Mult" },
  METAc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 55, bufferBps: 1500, upsideCapBps: 1400, seniorSharePct: 55, tenorDays: 30, volTag: "Dividend Mult" },
  ANTc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 60, bufferBps: 1500, upsideCapBps: 1500, seniorSharePct: 50, tenorDays: 30, volTag: "Private-Tech Proxy" },
  SPCXc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 65, bufferBps: 1500, upsideCapBps: 1600, seniorSharePct: 50, tenorDays: 30, volTag: "Aerospace Proxy" },
  MSTRc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 90, bufferBps: 2500, upsideCapBps: 2200, seniorSharePct: 45, tenorDays: 30, volTag: "High-Vol Treasury" },
  INTCc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 60, bufferBps: 1500, upsideCapBps: 1300, seniorSharePct: 50, tenorDays: 30, volTag: "Semiconductor" },
  CRCLc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 65, bufferBps: 1500, upsideCapBps: 1500, seniorSharePct: 50, tenorDays: 30, volTag: "Fintech Proxy" },
  SANc: { mode: "BUFFERED_COLLAR", seniorCouponBps: 50, bufferBps: 1500, upsideCapBps: 1200, seniorSharePct: 50, tenorDays: 30, volTag: "1.0106x Dividend" },
  PMc: { mode: "WATERFALL_TRANCHE", seniorCouponBps: 45, bufferBps: 1200, upsideCapBps: 1000, seniorSharePct: 60, tenorDays: 30, volTag: "1.5588x Corp Action" },
};

async function ethCall(to, data) {
  let lastErr = null;
  for (const rpc of BASE_MAINNET_RPCS) {
    try {
      const res = await fetch(rpc, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 1,
          method: "eth_call",
          params: [{ to, data }, "latest"],
        }),
      });
      if (!res.ok) throw new Error(`RPC ${rpc} HTTP ${res.status}`);
      const json = await res.json();
      if (json.error) throw new Error(`RPC error: ${json.error.message}`);
      if (json.result && json.result !== "0x") return json.result;
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr || new Error("All Base Mainnet RPCs failed");
}

async function fetchAllCoinbaseTokens() {
  const tokens = [];
  let pageToken = "";
  for (let page = 0; page < 15; page++) {
    const url = pageToken
      ? `${COINBASE_TOKENS_URL}?page_token=${encodeURIComponent(pageToken)}`
      : COINBASE_TOKENS_URL;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Coinbase stocks API HTTP ${res.status}`);
    const data = await res.json();
    if (Array.isArray(data.tokens)) tokens.push(...data.tokens);
    if (!data.next_page_token) break;
    pageToken = data.next_page_token;
  }
  return tokens;
}

async function readChainlinkFeed(feedAddress) {
  const [decHex, rdHex] = await Promise.all([
    ethCall(feedAddress, "0x313ce567"), // decimals()
    ethCall(feedAddress, "0xfeaf968c"), // latestRoundData()
  ]);
  const decimals = parseInt(decHex, 16);
  const roundId = BigInt("0x" + rdHex.slice(2, 66)).toString();
  const answer = BigInt("0x" + rdHex.slice(66, 130));
  const updatedAt = Number(BigInt("0x" + rdHex.slice(194, 258)));
  const navUsd = Number(answer) / 10 ** decimals;
  return { decimals, roundId, answerRaw: answer.toString(), navUsd, updatedAt };
}

export async function fetchAndBuildMarketSnapshot() {
  const [tokens, feedsRes] = await Promise.all([
    fetchAllCoinbaseTokens(),
    fetch(COINBASE_FEEDS_URL).then((r) => r.json()),
  ]);

  const navFeeds = feedsRes.nav_feeds || [];
  const feedByToken = new Map(navFeeds.map((f) => [f.contract_address.toLowerCase(), f.nav_feed_address]));
  const tokenBySymbol = new Map(tokens.map((t) => [t.symbol, t]));

  const nonOneMultipliers = tokens
    .filter((t) => Number(t.multiplier) !== 1)
    .map((t) => ({
      symbol: t.symbol,
      name: t.name,
      contractAddress: t.contract_address,
      multiplier: Number(t.multiplier),
      hasChainlinkNavFeed: feedByToken.has(t.contract_address.toLowerCase()),
    }))
    .sort((a, b) => b.multiplier - a.multiplier);

  const series = [];
  for (const symbol of FLAGSHIP_SYMBOLS) {
    const tok = tokenBySymbol.get(symbol);
    if (!tok) continue;
    const feedAddress = feedByToken.get(tok.contract_address.toLowerCase()) || null;
    let chainlink = null;
    if (feedAddress) {
      try {
        chainlink = await readChainlinkFeed(feedAddress);
      } catch (err) {
        chainlink = { error: err.message };
      }
    }

    const preset = SERIES_PRESETS[symbol] || {
      mode: "WATERFALL_TRANCHE",
      seniorCouponBps: 50,
      bufferBps: 1500,
      upsideCapBps: 1200,
      seniorSharePct: 50,
      tenorDays: 30,
      volTag: "B20 Equity",
    };

    const navUsd = chainlink?.navUsd ?? (symbol === "SANc" ? 10.0 : symbol === "PMc" ? 155.88 : 100.0);
    const mult = Number(tok.multiplier);
    const nav8 = priceToNav8(navUsd);
    const multWad = multiplierToWad(mult);
    const econ8 = economicPrice(nav8, multWad);
    const econUsd = Number(econ8) / 1e8;

    const modeEnum = preset.mode === "BUFFERED_COLLAR" ? PayoffMode.BUFFERED_COLLAR : PayoffMode.WATERFALL_TRANCHE;
    const scenarioCurve = buildScenarioGrid({
      mode: modeEnum,
      startEconPrice: econ8,
      seniorSharePct: preset.seniorSharePct,
      seniorCouponBps: preset.seniorCouponBps,
      bufferBps: preset.bufferBps,
      upsideCapBps: preset.upsideCapBps,
    });

    // Demonstrate 2:1 split immunity using exact BigInt arithmetic
    const splitNav8 = nav8 / 2n;
    const splitMultWad = multWad * 2n;
    const splitComparison = compareNaiveVsNormalized({
      mode: modeEnum,
      totalSeniorRaw: 500n * UNIT,
      totalJuniorRaw: 500n * UNIT,
      startNav: nav8,
      startMultWad: multWad,
      endNav: splitNav8,
      endMultWad: splitMultWad,
      seniorCouponBps: preset.seniorCouponBps,
      bufferBps: preset.bufferBps,
      upsideCapBps: preset.upsideCapBps,
    });

    series.push({
      symbol: tok.symbol,
      name: tok.name,
      isin: tok.isin,
      decimals: tok.decimals,
      totalSupply: tok.total_supply,
      iconUrl: tok.icon_url,
      contractAddress: tok.contract_address,
      multiplier: mult,
      navFeedAddress: feedAddress,
      navSource: chainlink?.navUsd ? "Chainlink Base Mainnet" : "Reference Model (No Live Feed)",
      navUsd: Number(navUsd.toFixed(4)),
      economicPriceUsd: Number(econUsd.toFixed(4)),
      navUpdatedAt: chainlink?.updatedAt ? new Date(chainlink.updatedAt * 1000).toISOString() : null,
      chainlinkRoundId: chainlink?.roundId || null,
      preset,
      annualizedSeniorApyPct: Number((((preset.seniorCouponBps / 100) * 365) / preset.tenorDays).toFixed(2)),
      downsideBufferPct:
        preset.mode === "BUFFERED_COLLAR"
          ? Number((preset.bufferBps / 100).toFixed(2))
          : Number((100 - preset.seniorSharePct).toFixed(2)),
      scenarioCurve,
      split2To1Proof: {
        naiveJuniorReturnPct: Number((splitComparison.naive.juniorReturnBps / 100).toFixed(2)),
        normalizedJuniorReturnPct: Number((splitComparison.normalized.juniorReturnBps / 100).toFixed(2)),
        naiveSeniorReturnPct: Number((splitComparison.naive.seniorReturnBps / 100).toFixed(2)),
        normalizedSeniorReturnPct: Number((splitComparison.normalized.seniorReturnBps / 100).toFixed(2)),
      },
    });
  }

  const snapshot = {
    fetchedAt: new Date().toISOString(),
    network: "Base Mainnet (Read-Only Telemetry, chainId 8453)",
    sources: {
      coinbaseRegistry: COINBASE_TOKENS_URL,
      coinbaseNavFeeds: COINBASE_FEEDS_URL,
      rpc: BASE_MAINNET_RPC,
    },
    registryStats: {
      totalB20Tokens: tokens.length,
      totalChainlinkNavFeeds: navFeeds.length,
      activeCorporateActionMultipliers: nonOneMultipliers.length,
      maxMultiplierSymbol: nonOneMultipliers[0]?.symbol || "SNDKc",
      maxMultiplierValue: nonOneMultipliers[0]?.multiplier || 8,
    },
    nonOneMultipliers,
    series,
  };

  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, JSON.stringify(snapshot, null, 2));
  return snapshot;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const snap = await fetchAndBuildMarketSnapshot();
  console.log(
    `Saved ${snap.series.length} flagship B20 structured series (${snap.registryStats.totalB20Tokens} registry tokens, ${snap.registryStats.totalChainlinkNavFeeds} live Chainlink feeds, ${snap.registryStats.activeCorporateActionMultipliers} non-1.0x multipliers) -> ${OUT_FILE}`
  );
}
