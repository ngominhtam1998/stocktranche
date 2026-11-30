import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  WAD,
  UNIT,
  PayoffMode,
  mulDiv,
  multiplierToWad,
  priceToNav8,
  economicPrice,
  computePayoff,
  compareNaiveVsNormalized,
  buildScenarioGrid,
} from "./payoff.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MARKET_FILE = path.resolve(__dirname, "..", "web", "data", "mainnet_market.json");

test("1. mulDiv matches Solidity floor division and throws on zero", () => {
  assert.equal(mulDiv(100n * UNIT, 10_050n, 10_000n), 100_50000000n);
  assert.equal(mulDiv(733_80000000n, 8n * WAD, WAD), 5870_40000000n);
  assert.throws(() => mulDiv(10n, 10n, 0n), /DivisionByZero/);
});

test("2. B20 economicPrice invariance under exact 2:1 and 8:1 stock splits", () => {
  const nvdaMult = multiplierToWad("1.0005379395763694");
  const nvdaPre = economicPrice(147_04000000n, nvdaMult);
  const nvdaPost2 = economicPrice(73_52000000n, nvdaMult * 2n);
  assert.equal(nvdaPost2, nvdaPre);

  const sndkPre = economicPrice(733_80000000n, WAD);
  const sndkPost8 = economicPrice(91_72500000n, 8n * WAD);
  assert.equal(sndkPost8, sndkPre);
});

test("3. Waterfall flat market pays Senior exact +50 bps coupon with exact conservation", () => {
  const p0 = economicPrice(147_04000000n, multiplierToWad("1.0005379395763694"));
  const res = computePayoff({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startEconPrice: p0,
    endEconPrice: p0,
    seniorCouponBps: 50,
  });
  assert.equal(res.seniorReturnBps, 50);
  assert.equal(res.juniorReturnBps, -50);
  assert.equal(res.seniorPayoutUsd + res.juniorPayoutUsd, res.totalVaultUsd);
  assert.equal(res.seniorRawPool + res.juniorRawPool, 200n * UNIT);
});

test("4. Waterfall -20% drop keeps Senior 100% principal + coupon protected", () => {
  const p0 = priceToNav8(147.04);
  const p1 = priceToNav8(117.632); // -20%
  const res = computePayoff({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startEconPrice: p0,
    endEconPrice: p1,
    seniorCouponBps: 50,
  });
  assert.equal(res.seniorReturnBps, 50);
  assert.ok(res.juniorPayoutUsd > 0n);
  assert.equal(res.seniorPayoutUsd + res.juniorPayoutUsd, res.totalVaultUsd);
});

test("5. Waterfall -60% extreme crash wipes Junior cleanly to 0 and gives Senior 100% remaining collateral", () => {
  const p0 = priceToNav8(147.04);
  const p1 = priceToNav8(58.816); // -60%
  const res = computePayoff({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startEconPrice: p0,
    endEconPrice: p1,
    seniorCouponBps: 50,
  });
  assert.equal(res.juniorPayoutUsd, 0n);
  assert.equal(res.juniorRawPool, 0n);
  assert.equal(res.seniorPayoutUsd, res.totalVaultUsd);
  assert.equal(res.seniorRawPool, 200n * UNIT);
});

test("6. Waterfall +25% rally caps Senior at +50 bps and gives Junior +49.50% leveraged alpha", () => {
  const p0 = priceToNav8(147.04);
  const p1 = priceToNav8(183.8); // +25%
  const res = computePayoff({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startEconPrice: p0,
    endEconPrice: p1,
    seniorCouponBps: 50,
  });
  assert.equal(res.seniorReturnBps, 50);
  assert.equal(res.juniorReturnBps, 4950);
});

test("7. Buffered Collar protects Senior 100% inside 15% buffer (-10% drop)", () => {
  const res = computePayoff({
    mode: PayoffMode.BUFFERED_COLLAR,
    totalSeniorRaw: 500n * UNIT,
    totalJuniorRaw: 500n * UNIT,
    startEconPrice: 10_00000000n,
    endEconPrice: 9_00000000n,
    bufferBps: 1500,
    upsideCapBps: 1200,
  });
  assert.equal(res.seniorPayoutUsd, 5_000n * UNIT);
  assert.equal(res.juniorPayoutUsd, 4_000n * UNIT);
  assert.equal(res.seniorReturnBps, 0);
});

test("8. Buffered Collar beyond buffer (-25% drop, 15% buffer) limits Senior loss to -10%", () => {
  const res = computePayoff({
    mode: PayoffMode.BUFFERED_COLLAR,
    totalSeniorRaw: 500n * UNIT,
    totalJuniorRaw: 500n * UNIT,
    startEconPrice: 10_00000000n,
    endEconPrice: 7_50000000n,
    bufferBps: 1500,
    upsideCapBps: 1200,
  });
  assert.equal(res.seniorPayoutUsd, 4_500n * UNIT);
  assert.equal(res.juniorPayoutUsd, 3_000n * UNIT);
  assert.equal(res.seniorReturnBps, -1000);
});

test("9. Buffered Collar upside cap (+30% rally, +12% cap) gives Junior +48% call-wing alpha", () => {
  const res = computePayoff({
    mode: PayoffMode.BUFFERED_COLLAR,
    totalSeniorRaw: 500n * UNIT,
    totalJuniorRaw: 500n * UNIT,
    startEconPrice: 10_00000000n,
    endEconPrice: 13_00000000n,
    bufferBps: 1500,
    upsideCapBps: 1200,
  });
  assert.equal(res.seniorPayoutUsd, 5_600n * UNIT);
  assert.equal(res.juniorPayoutUsd, 7_400n * UNIT);
  assert.equal(res.seniorReturnBps, 1200);
  assert.equal(res.juniorReturnBps, 4800);
});

test("10. Naive vs B20-Normalized comparison proves 8:1 SNDKc split wipes naive Junior while StockTranche has 0 distortion", () => {
  const cmp = compareNaiveVsNormalized({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startNav: 733_80000000n,
    startMultWad: WAD,
    endNav: 91_72500000n,
    endMultWad: 8n * WAD,
    seniorCouponBps: 50,
  });
  assert.equal(cmp.naive.juniorPayoutUsd, 0n);
  assert.equal(cmp.naive.juniorReturnBps, -10000);
  assert.equal(cmp.normalized.seniorReturnBps, 50);
  assert.equal(cmp.normalized.juniorReturnBps, -50);
});

test("11. SANc dividend multiplier (+1.0571%) flows positively to Junior residual alpha", () => {
  const p0 = economicPrice(10_00000000n, WAD);
  const p1 = economicPrice(10_00000000n, multiplierToWad("1.0105710788687274"));
  const res = computePayoff({
    mode: PayoffMode.WATERFALL_TRANCHE,
    totalSeniorRaw: 100n * UNIT,
    totalJuniorRaw: 100n * UNIT,
    startEconPrice: p0,
    endEconPrice: p1,
    seniorCouponBps: 50,
  });
  assert.ok(res.juniorPayoutUsd > res.juniorPrincipalUsd);
  assert.equal(res.seniorPayoutUsd + res.juniorPayoutUsd, res.totalVaultUsd);
});

test("12. Scenario grid and live mainnet_market.json snapshot satisfy full schema and exact conservation", () => {
  const grid = buildScenarioGrid({
    mode: PayoffMode.WATERFALL_TRANCHE,
    startEconPrice: 147_04000000n,
    seniorSharePct: 50,
    seniorCouponBps: 50,
  });
  assert.equal(grid.length, 9);
  for (const pt of grid) {
    assert.ok(Math.abs(pt.seniorPayoutUsd + pt.juniorPayoutUsd - pt.totalVaultUsd) < 1e-6);
  }

  assert.ok(fs.existsSync(MARKET_FILE), "mainnet_market.json should exist");
  const snap = JSON.parse(fs.readFileSync(MARKET_FILE, "utf8"));
  assert.ok(snap.series.length >= 10, "at least 10 flagship B20 series");
  assert.ok(snap.series.some((s) => s.symbol === "NVDAc" && s.navUsd > 0));
  assert.ok(snap.series.some((s) => s.symbol === "SNDKc" && s.multiplier === 8));
  assert.ok(snap.series.some((s) => s.symbol === "SANc" && s.multiplier > 1.01));
});
