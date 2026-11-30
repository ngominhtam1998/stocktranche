/**
 * StockTranche exact BigInt payoff engine — bit-for-bit parity with StockTrancheEngine.sol.
 * Units:
 *  - raw B20 token amounts: 8 decimals (UNIT = 1e8)
 *  - Chainlink NAV prices: 8 decimals (UNIT = 1e8)
 *  - B20 corporate-action multipliers: 18 decimals (WAD = 1e18)
 *  - basis points: BPS = 10_000
 */

export const WAD = 10n ** 18n;
export const UNIT = 10n ** 8n;
export const BPS = 10_000n;

export const PayoffMode = Object.freeze({
  WATERFALL_TRANCHE: 0,
  BUFFERED_COLLAR: 1,
});

/** Overflow-safe floor(a * b / d) matching FullMath.mulDiv in Solidity. */
export function mulDiv(a, b, d) {
  const x = BigInt(a);
  const y = BigInt(b);
  const den = BigInt(d);
  if (den <= 0n) throw new Error("DivisionByZero");
  if (x < 0n || y < 0n) throw new Error("NegativeOperand");
  return (x * y) / den;
}

/** Convert decimal float/string multiplier (e.g. 1.0005379395763694 or 8) to 1e18 BigInt. */
export function multiplierToWad(mult) {
  const str = typeof mult === "string" ? mult : Number(mult).toFixed(18);
  const [intPart, fracPart = ""] = str.split(".");
  const padded = (fracPart + "000000000000000000").slice(0, 18);
  return BigInt(intPart) * WAD + BigInt(padded);
}

/** Convert decimal USD price to 8-decimal BigInt. */
export function priceToNav8(usd) {
  const str = typeof usd === "string" ? usd : Number(usd).toFixed(8);
  const [intPart, fracPart = ""] = str.split(".");
  const padded = (fracPart + "00000000").slice(0, 8);
  return BigInt(intPart) * UNIT + BigInt(padded);
}

/** Multiplier-normalized economic price per 1 raw B20 token (8 decimals USD). */
export function economicPrice(nav8, multWad) {
  return mulDiv(nav8, multWad, WAD);
}

/**
 * Exact waterfall & buffered collar payoff calculation matching StockTrancheEngine.computePayoff.
 */
export function computePayoff({
  mode,
  totalSeniorRaw,
  totalJuniorRaw,
  startEconPrice,
  endEconPrice,
  seniorCouponBps = 0,
  bufferBps = 0,
  upsideCapBps = 0,
}) {
  const sRaw = BigInt(totalSeniorRaw);
  const jRaw = BigInt(totalJuniorRaw);
  const p0 = BigInt(startEconPrice);
  const p1 = BigInt(endEconPrice);
  const coupon = BigInt(seniorCouponBps);
  const buf = BigInt(bufferBps);
  const cap = BigInt(upsideCapBps);

  if (p0 <= 0n || p1 <= 0n) throw new Error("ZeroEconomicPrice");

  const totalRaw = sRaw + jRaw;
  const seniorPrincipalUsd = mulDiv(sRaw, p0, UNIT);
  const juniorPrincipalUsd = mulDiv(jRaw, p0, UNIT);
  const totalVaultUsd = mulDiv(totalRaw, p1, UNIT);

  let seniorTargetUsd;
  if (mode === PayoffMode.WATERFALL_TRANCHE) {
    seniorTargetUsd = mulDiv(seniorPrincipalUsd, BPS + coupon, BPS);
  } else if (mode === PayoffMode.BUFFERED_COLLAR) {
    if (p1 >= p0) {
      const uncappedUsd = mulDiv(seniorPrincipalUsd, p1, p0);
      const cappedUsd = mulDiv(seniorPrincipalUsd, BPS + cap, BPS);
      seniorTargetUsd = uncappedUsd < cappedUsd ? uncappedUsd : cappedUsd;
    } else {
      const floorPrice = mulDiv(p0, BPS - buf, BPS);
      if (p1 >= floorPrice) {
        seniorTargetUsd = seniorPrincipalUsd;
      } else {
        const bufferedPrice = p1 + mulDiv(p0, buf, BPS);
        seniorTargetUsd = mulDiv(seniorPrincipalUsd, bufferedPrice, p0);
      }
    }
  } else {
    throw new Error(`UnknownPayoffMode:${mode}`);
  }

  const seniorPayoutUsd = seniorTargetUsd < totalVaultUsd ? seniorTargetUsd : totalVaultUsd;
  const juniorPayoutUsd = totalVaultUsd - seniorPayoutUsd;

  let seniorRawPool = 0n;
  let juniorRawPool = totalRaw;
  if (totalVaultUsd > 0n) {
    seniorRawPool = mulDiv(totalRaw, seniorPayoutUsd, totalVaultUsd);
    if (seniorRawPool > totalRaw) seniorRawPool = totalRaw;
    juniorRawPool = totalRaw - seniorRawPool;
  }

  const roundBps = (payout, principal) => {
    if (principal === 0n) return 0;
    const diff = payout - principal;
    const scaled = diff * BPS;
    return Number((scaled >= 0n ? scaled + principal / 2n : scaled - principal / 2n) / principal);
  };

  return {
    seniorPrincipalUsd,
    juniorPrincipalUsd,
    totalVaultUsd,
    seniorPayoutUsd,
    juniorPayoutUsd,
    seniorRawPool,
    juniorRawPool,
    seniorReturnBps: roundBps(seniorPayoutUsd, seniorPrincipalUsd),
    juniorReturnBps: roundBps(juniorPayoutUsd, juniorPrincipalUsd),
  };
}

/** Compare naive raw-NAV DeFi vault vs StockTranche B20-normalized vault on a corporate action. */
export function compareNaiveVsNormalized({
  mode,
  totalSeniorRaw,
  totalJuniorRaw,
  startNav,
  startMultWad,
  endNav,
  endMultWad,
  seniorCouponBps = 50,
  bufferBps = 1500,
  upsideCapBps = 1200,
}) {
  const naive = computePayoff({
    mode,
    totalSeniorRaw,
    totalJuniorRaw,
    startEconPrice: startNav,
    endEconPrice: endNav,
    seniorCouponBps,
    bufferBps,
    upsideCapBps,
  });

  const normalized = computePayoff({
    mode,
    totalSeniorRaw,
    totalJuniorRaw,
    startEconPrice: economicPrice(startNav, startMultWad),
    endEconPrice: economicPrice(endNav, endMultWad),
    seniorCouponBps,
    bufferBps,
    upsideCapBps,
  });

  return { naive, normalized };
}

/** Generate shock-curve points from -50% to +60% for charting & scenario tables. */
export function buildScenarioGrid({
  mode,
  startEconPrice,
  seniorSharePct = 50,
  seniorCouponBps = 50,
  bufferBps = 1500,
  upsideCapBps = 1200,
  shocksPct = [-50, -35, -20, -10, 0, 10, 25, 40, 60],
}) {
  const totalRaw = 1000n * UNIT;
  const sRaw = (totalRaw * BigInt(seniorSharePct)) / 100n;
  const jRaw = totalRaw - sRaw;
  const p0 = BigInt(startEconPrice);

  return shocksPct.map((shockPct) => {
    const p1 = (p0 * BigInt(100 + shockPct)) / 100n;
    const res = computePayoff({
      mode,
      totalSeniorRaw: sRaw,
      totalJuniorRaw: jRaw,
      startEconPrice: p0,
      endEconPrice: p1 > 0n ? p1 : 1n,
      seniorCouponBps,
      bufferBps,
      upsideCapBps,
    });
    return {
      shockPct,
      seniorReturnPct: Number((res.seniorReturnBps / 100).toFixed(2)),
      juniorReturnPct: Number((res.juniorReturnBps / 100).toFixed(2)),
      seniorPayoutUsd: Number(res.seniorPayoutUsd) / 1e8,
      juniorPayoutUsd: Number(res.juniorPayoutUsd) / 1e8,
      totalVaultUsd: Number(res.totalVaultUsd) / 1e8,
    };
  });
}
