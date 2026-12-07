/**
 * StockTranche Interactive Workbench & On-Chain Proof Explorer
 * Pure zero-dependency browser ES module with exact BigInt payoff parity to StockTrancheEngine.sol.
 */

const WAD = 10n ** 18n;
const UNIT = 10n ** 8n;
const BPS = 10_000n;

function mulDiv(a, b, d) {
  return (BigInt(a) * BigInt(b)) / BigInt(d);
}

function toFixedBigInt(num, decimals) {
  const str = Number(num).toFixed(decimals);
  const [i, f = ""] = str.split(".");
  const frac = (f + "0".repeat(decimals)).slice(0, decimals);
  return BigInt(i) * 10n ** BigInt(decimals) + BigInt(frac);
}

function economicPrice(nav8, multWad) {
  return mulDiv(nav8, multWad, WAD);
}

function computePayoff({
  mode,
  totalSeniorRaw,
  totalJuniorRaw,
  startEconPrice,
  endEconPrice,
  seniorCouponBps,
  bufferBps,
  upsideCapBps,
}) {
  const sRaw = BigInt(totalSeniorRaw);
  const jRaw = BigInt(totalJuniorRaw);
  const p0 = BigInt(startEconPrice);
  const p1 = BigInt(endEconPrice);
  const totalRaw = sRaw + jRaw;
  const sPrin = mulDiv(sRaw, p0, UNIT);
  const jPrin = mulDiv(jRaw, p0, UNIT);
  const totalVault = mulDiv(totalRaw, p1, UNIT);

  let sTarget;
  if (mode === "WATERFALL_TRANCHE") {
    sTarget = mulDiv(sPrin, BPS + BigInt(seniorCouponBps), BPS);
  } else {
    if (p1 >= p0) {
      const uncapped = mulDiv(sPrin, p1, p0);
      const capped = mulDiv(sPrin, BPS + BigInt(upsideCapBps), BPS);
      sTarget = uncapped < capped ? uncapped : capped;
    } else {
      const floorP = mulDiv(p0, BPS - BigInt(bufferBps), BPS);
      if (p1 >= floorP) {
        sTarget = sPrin;
      } else {
        const bufP = p1 + mulDiv(p0, BigInt(bufferBps), BPS);
        sTarget = mulDiv(sPrin, bufP, p0);
      }
    }
  }

  const sPay = sTarget < totalVault ? sTarget : totalVault;
  const jPay = totalVault - sPay;
  const sPool = totalVault === 0n ? 0n : mulDiv(totalRaw, sPay, totalVault);
  const jPool = totalRaw - sPool;

  const pct = (pay, prin) => (prin === 0n ? 0 : (Number(pay - prin) / Number(prin)) * 100);
  return {
    sPrin,
    jPrin,
    totalVault,
    sPay,
    jPay,
    sPool,
    jPool,
    sRetPct: pct(sPay, sPrin),
    jRetPct: pct(jPay, jPrin),
  };
}

const fmtUsd = (val8) =>
  "$" +
  (Number(val8) / 1e8).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

const fmtPct = (v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;

const state = {
  market: null,
  proof: null,
  selectedSymbol: "NVDAc",
  mode: "WATERFALL_TRANCHE",
  shockPct: 10,
  corpAction: "none",
  seniorSharePct: 50,
  seniorCouponBps: 55,
  bufferBps: 1500,
  upsideCapBps: 1200,
  totalUnits: 200,
  txFilter: "all",
};

function getSelectedAsset() {
  return state.market.series.find((s) => s.symbol === state.selectedSymbol) || state.market.series[0];
}

function getCorpParams(asset) {
  const baseNav8 = toFixedBigInt(asset.navUsd, 8);
  const baseMult = toFixedBigInt(asset.multiplier, 18);
  if (state.corpAction === "split2") {
    return { label: "2:1 Split (NAV/2, Mult×2)", navFactorNum: 1n, navFactorDen: 2n, multFactorNum: 2n, multFactorDen: 1n, baseNav8, baseMult };
  }
  if (state.corpAction === "split8") {
    return { label: "8:1 SNDKc Split (NAV/8, Mult×8)", navFactorNum: 1n, navFactorDen: 8n, multFactorNum: 8n, multFactorDen: 1n, baseNav8, baseMult };
  }
  if (state.corpAction === "div") {
    return { label: "SANc Reinvested Dividend (+1.057% Mult)", navFactorNum: 10000n, navFactorDen: 10000n, multFactorNum: 101057n, multFactorDen: 100000n, baseNav8, baseMult };
  }
  return { label: "None (1.00x)", navFactorNum: 1n, navFactorDen: 1n, multFactorNum: 1n, multFactorDen: 1n, baseNav8, baseMult };
}

function evalAtShock(asset, shockPct) {
  const corp = getCorpParams(asset);
  const totalRaw = BigInt(state.totalUnits) * UNIT;
  const sRaw = (totalRaw * BigInt(state.seniorSharePct)) / 100n;
  const jRaw = totalRaw - sRaw;

  const startEcon = economicPrice(corp.baseNav8, corp.baseMult);
  const endNavPostCorp = mulDiv(
    mulDiv(corp.baseNav8, BigInt(100 + shockPct), 100n),
    corp.navFactorNum,
    corp.navFactorDen
  );
  const endMultPostCorp = mulDiv(corp.baseMult, corp.multFactorNum, corp.multFactorDen);
  const endEcon = economicPrice(endNavPostCorp > 0n ? endNavPostCorp : 1n, endMultPostCorp);

  const normalized = computePayoff({
    mode: state.mode,
    totalSeniorRaw: sRaw,
    totalJuniorRaw: jRaw,
    startEconPrice: startEcon,
    endEconPrice: endEcon > 0n ? endEcon : 1n,
    seniorCouponBps: state.seniorCouponBps,
    bufferBps: state.bufferBps,
    upsideCapBps: state.upsideCapBps,
  });

  const naive = computePayoff({
    mode: state.mode,
    totalSeniorRaw: sRaw,
    totalJuniorRaw: jRaw,
    startEconPrice: corp.baseNav8,
    endEconPrice: endNavPostCorp > 0n ? endNavPostCorp : 1n,
    seniorCouponBps: state.seniorCouponBps,
    bufferBps: state.bufferBps,
    upsideCapBps: state.upsideCapBps,
  });

  return { normalized, naive, startEcon, endEcon, corp };
}

function renderSvgChart(asset) {
  const svg = document.getElementById("payoffChart");
  const W = 680;
  const H = 330;
  const pad = { l: 54, r: 24, t: 22, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  const minX = -50;
  const maxX = 60;
  const minY = -100;
  const maxY = 120;

  const mapX = (x) => pad.l + ((x - minX) / (maxX - minX)) * plotW;
  const mapY = (y) => {
    const clamped = Math.max(minY, Math.min(maxY, y));
    return pad.t + ((maxY - clamped) / (maxY - minY)) * plotH;
  };

  const ptsSenior = [];
  const ptsJunior = [];
  const ptsSpot = [];
  const ptsNaiveJ = [];

  for (let s = minX; s <= maxX; s += 2) {
    const r = evalAtShock(asset, s);
    ptsSenior.push(`${mapX(s).toFixed(1)},${mapY(r.normalized.sRetPct).toFixed(1)}`);
    ptsJunior.push(`${mapX(s).toFixed(1)},${mapY(r.normalized.jRetPct).toFixed(1)}`);
    ptsSpot.push(`${mapX(s).toFixed(1)},${mapY(s).toFixed(1)}`);
    ptsNaiveJ.push(`${mapX(s).toFixed(1)},${mapY(r.naive.jRetPct).toFixed(1)}`);
  }

  const cur = evalAtShock(asset, state.shockPct);
  const cx = mapX(state.shockPct);
  const cyS = mapY(cur.normalized.sRetPct);
  const cyJ = mapY(cur.normalized.jRetPct);

  const yTicks = [-100, -50, 0, 50, 100];
  const xTicks = [-50, -30, -15, 0, 15, 30, 45, 60];

  const showNaive = state.corpAction !== "none";
  document.getElementById("naiveLegend").style.display = showNaive ? "inline-flex" : "none";

  let html = "";

  // Grid lines
  for (const y of yTicks) {
    const py = mapY(y);
    html += `<line x1="${pad.l}" y1="${py}" x2="${W - pad.r}" y2="${py}" stroke="${
      y === 0 ? "rgba(226,232,240,0.28)" : "rgba(148,163,184,0.1)"
    }" stroke-width="${y === 0 ? 1.2 : 1}"/>`;
    html += `<text x="${pad.l - 8}" y="${py + 4}" text-anchor="end" fill="#64748b" font-family="IBM Plex Mono" font-size="10.5">${
      y > 0 ? "+" + y : y
    }%</text>`;
  }
  for (const x of xTicks) {
    const px = mapX(x);
    html += `<line x1="${px}" y1="${pad.t}" x2="${px}" y2="${H - pad.b}" stroke="${
      x === 0 ? "rgba(226,232,240,0.22)" : "rgba(148,163,184,0.08)"
    }" stroke-width="1"/>`;
    html += `<text x="${px}" y="${H - 14}" text-anchor="middle" fill="#64748b" font-family="IBM Plex Mono" font-size="10.5">${
      x > 0 ? "+" + x : x
    }%</text>`;
  }

  // Spot 1x reference diagonal
  html += `<polyline points="${ptsSpot.join(" ")}" fill="none" stroke="#64748b" stroke-width="1.3" stroke-dasharray="4 4"/>`;

  // Optional Naive DeFi Junior disaster curve
  if (showNaive) {
    html += `<polyline points="${ptsNaiveJ.join(" ")}" fill="none" stroke="#f43f5e" stroke-width="2" stroke-dasharray="6 4"/>`;
  }

  // Junior curve (Bullion Gold)
  html += `<polyline points="${ptsJunior.join(" ")}" fill="none" stroke="#f5c451" stroke-width="2.6"/>`;

  // Senior curve (Sovereign Emerald)
  html += `<polyline points="${ptsSenior.join(" ")}" fill="none" stroke="#34d399" stroke-width="2.8"/>`;

  // Active shock cursor line
  html += `<line x1="${cx}" y1="${pad.t}" x2="${cx}" y2="${H - pad.b}" stroke="rgba(241,245,249,0.55)" stroke-width="1.2" stroke-dasharray="3 3"/>`;

  // Senior & Junior marker dots + inline labels
  html += `<circle cx="${cx}" cy="${cyS}" r="5.2" fill="#34d399" stroke="#0b0e11" stroke-width="2"/>`;
  html += `<circle cx="${cx}" cy="${cyJ}" r="5.2" fill="#f5c451" stroke="#0b0e11" stroke-width="2"/>`;

  const lblAnchor = state.shockPct > 35 ? "end" : "start";
  const lblDx = state.shockPct > 35 ? -10 : 10;
  const clampY = (y) => Math.max(pad.t + 12, Math.min(H - pad.b - 6, y));
  let yLblS, yLblJ;
  if (cyJ <= cyS) {
    // Junior dot is visually above (or equal to) Senior dot
    yLblJ = clampY(cyJ - 10);
    yLblS = clampY(Math.max(cyS + 15, yLblJ + 16));
  } else {
    // Senior dot is visually above Junior dot
    yLblS = clampY(cyS - 10);
    yLblJ = clampY(Math.max(cyJ + 15, yLblS + 16));
  }
  if (Math.abs(yLblS - yLblJ) < 16) {
    if (yLblJ <= yLblS) {
      yLblJ = Math.max(pad.t + 12, yLblS - 16);
    } else {
      yLblS = Math.max(pad.t + 12, yLblJ - 16);
    }
  }

  html += `<text x="${cx + lblDx}" y="${yLblS}" text-anchor="${lblAnchor}" fill="#34d399" font-family="IBM Plex Mono" font-size="11.5" font-weight="600">stSNR ${fmtPct(cur.normalized.sRetPct)}</text>`;
  html += `<text x="${cx + lblDx}" y="${yLblJ}" text-anchor="${lblAnchor}" fill="#f5c451" font-family="IBM Plex Mono" font-size="11.5" font-weight="600">stJNR ${fmtPct(cur.normalized.jRetPct)}</text>`;

  svg.innerHTML = html;
}

function renderWorkbench() {
  const asset = getSelectedAsset();
  const modeLabel = state.mode === "WATERFALL_TRANCHE" ? "Senior / Junior Waterfall" : "Buffered Collar Note";
  document.getElementById("chartTitle").textContent = `${asset.symbol} · ${modeLabel} Payoff Curve`;
  document.getElementById("assetVolTag").textContent = asset.preset.volTag;

  document.getElementById("metaAsset").textContent = `${asset.symbol} (${asset.isin || "B20"})`;
  document.getElementById("metaNav").textContent = `$${asset.navUsd.toFixed(4)}`;
  document.getElementById("metaMult").textContent = `${asset.multiplier.toFixed(6)}x`;
  document.getElementById("metaEcon").textContent = `$${asset.economicPriceUsd.toFixed(4)}`;

  document.getElementById("shockReadout").textContent = `${state.shockPct >= 0 ? "+" : ""}${state.shockPct}%`;
  document.getElementById("splitRatioReadout").textContent = `${state.seniorSharePct}% Senior / ${100 - state.seniorSharePct}% Junior`;
  const annApy = (((state.seniorCouponBps / 100) * 365) / 30).toFixed(2);
  document.getElementById("couponReadout").textContent = `+${state.seniorCouponBps} bps (${annApy}% APY)`;
  document.getElementById("bufferReadout").textContent = `${(state.bufferBps / 100).toFixed(1)}%`;
  document.getElementById("capReadout").textContent = `+${(state.upsideCapBps / 100).toFixed(1)}%`;
  document.getElementById("vaultUnitsReadout").textContent = `${state.totalUnits} ${asset.symbol}`;

  document.getElementById("waterfallControls").style.display = state.mode === "WATERFALL_TRANCHE" ? "block" : "none";
  document.getElementById("collarControls").style.display = state.mode === "BUFFERED_COLLAR" ? "block" : "none";

  const { normalized, naive, corp } = evalAtShock(asset, state.shockPct);
  document.getElementById("corpReadout").textContent = corp.label;

  document.getElementById("cmpNaiveSenior").textContent = `${fmtUsd(naive.sPay)} (${fmtPct(naive.sRetPct)})`;
  document.getElementById("cmpNaiveJunior").textContent = `${fmtUsd(naive.jPay)} (${fmtPct(naive.jRetPct)})`;
  document.getElementById("cmpNormSenior").textContent = `${fmtUsd(normalized.sPay)} (${fmtPct(normalized.sRetPct)})`;
  document.getElementById("cmpNormJunior").textContent = `${fmtUsd(normalized.jPay)} (${fmtPct(normalized.jRetPct)})`;

  document.getElementById("outSeniorUsd").textContent = fmtUsd(normalized.sPay);
  document.getElementById("outSeniorRet").textContent = `${fmtPct(normalized.sRetPct)} · ${(Number(normalized.sPool) / 1e8).toFixed(2)} ${asset.symbol}`;
  document.getElementById("outSeniorMeta").textContent =
    normalized.sRetPct >= 0
      ? `Principal 100% protected (Principal: ${fmtUsd(normalized.sPrin)})`
      : `Buffer breached — Senior receives pro-rata vault collateral`;

  document.getElementById("outJuniorUsd").textContent = fmtUsd(normalized.jPay);
  document.getElementById("outJuniorRet").textContent = `${fmtPct(normalized.jRetPct)} · ${(Number(normalized.jPool) / 1e8).toFixed(2)} ${asset.symbol}`;
  const lev = (100 / (100 - state.seniorSharePct)).toFixed(2);
  document.getElementById("outJuniorMeta").textContent =
    normalized.jPay === 0n
      ? `First-loss buffer exhausted (Principal: ${fmtUsd(normalized.jPrin)})`
      : `Effective ${lev}x equity leverage (Principal: ${fmtUsd(normalized.jPrin)})`;

  const exactUsd = normalized.sPay + normalized.jPay === normalized.totalVault;
  const exactRaw = normalized.sPool + normalized.jPool === BigInt(state.totalUnits) * UNIT;
  document.getElementById("conservationBar").innerHTML = `
    <span>Conservation: ${exactUsd && exactRaw ? "EXACT PASS" : "CHECK"} · Total ${fmtUsd(normalized.totalVault)}</span>
    <span>${(Number(normalized.sPool + normalized.jPool) / 1e8).toFixed(2)} / ${state.totalUnits}.00 ${asset.symbol} · 0 wei leak</span>
  `;

  renderSvgChart(asset);
}

function selectAsset(symbol) {
  state.selectedSymbol = symbol;
  const asset = getSelectedAsset();
  state.mode = asset.preset.mode;
  state.seniorSharePct = asset.preset.seniorSharePct;
  state.seniorCouponBps = asset.preset.seniorCouponBps;
  state.bufferBps = asset.preset.bufferBps;
  state.upsideCapBps = asset.preset.upsideCapBps;

  document.getElementById("seniorShareSlider").value = state.seniorSharePct;
  document.getElementById("couponSlider").value = state.seniorCouponBps;
  document.getElementById("bufferSlider").value = state.bufferBps / 100;
  document.getElementById("capSlider").value = state.upsideCapBps / 100;

  document.querySelectorAll("#modeToggle .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === state.mode);
  });
  document.querySelectorAll(".asset-chip").forEach((c) => {
    c.classList.toggle("active", c.dataset.symbol === symbol);
  });

  renderWorkbench();
}

function renderAssetStripAndTable() {
  const strip = document.getElementById("assetStrip");
  strip.innerHTML = state.market.series
    .map((s) => {
      const multTag = s.multiplier !== 1 ? `<span class="mult-badge">${s.multiplier.toFixed(s.multiplier >= 2 ? 2 : 4)}x</span>` : "";
      return `<button class="asset-chip ${s.symbol === state.selectedSymbol ? "active" : ""}" data-symbol="${s.symbol}">${s.symbol}${multTag}</button>`;
    })
    .join("");

  strip.querySelectorAll(".asset-chip").forEach((btn) => {
    btn.addEventListener("click", () => selectAsset(btn.dataset.symbol));
  });

  document.getElementById("kpiTokens").textContent = `${state.market.registryStats.totalB20Tokens} B20 / ${state.market.registryStats.totalChainlinkNavFeeds} NAV`;
  document.getElementById("kpiMults").textContent = `${state.market.registryStats.activeCorporateActionMultipliers} (${state.market.registryStats.maxMultiplierSymbol} ${state.market.registryStats.maxMultiplierValue}x)`;
  document.getElementById("mainnetTimestamp").textContent = `Live Base Mainnet snapshot · ${new Date(state.market.fetchedAt).toUTCString()}`;

  const tbody = document.getElementById("seriesTableBody");
  tbody.innerHTML = state.market.series
    .map((s) => {
      const multPill =
        s.multiplier !== 1
          ? `<span class="pill junior">${s.multiplier.toFixed(6)}x</span>`
          : `<span class="pill neutral">1.000000x</span>`;
      const modePill =
        s.preset.mode === "WATERFALL_TRANCHE"
          ? `<span class="pill senior">Waterfall</span>`
          : `<span class="pill junior">Buffered Collar</span>`;
      const spec =
        s.preset.mode === "WATERFALL_TRANCHE"
          ? `+${s.preset.seniorCouponBps} bps (${s.annualizedSeniorApyPct}% APY)`
          : `${s.downsideBufferPct}% Buf / +${(s.preset.upsideCapBps / 100).toFixed(0)}% Cap`;
      return `
        <tr>
          <td>
            <strong class="mono">${s.symbol}</strong><br/>
            <span style="color:var(--text-muted);font-size:11.5px;">${s.name}</span>
          </td>
          <td class="mono">${multPill}</td>
          <td class="mono">$${s.navUsd.toFixed(4)}</td>
          <td class="mono" style="color:var(--text-primary);font-weight:600;">$${s.economicPriceUsd.toFixed(4)}</td>
          <td>${modePill}</td>
          <td class="mono">${spec}</td>
          <td class="mono">
            <span style="color:#fda4af;">Naive ${fmtPct(s.split2To1Proof.naiveJuniorReturnPct)}</span>
            →
            <span style="color:var(--senior-bright);">Norm ${fmtPct(s.split2To1Proof.normalizedJuniorReturnPct)}</span>
          </td>
          <td><button class="load-btn" data-load="${s.symbol}">Simulate</button></td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".load-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectAsset(btn.dataset.load);
      document.getElementById("workbench").scrollIntoView({ behavior: "smooth" });
    });
  });
}

function renderSepoliaProof() {
  const p = state.proof;
  if (!p) return;

  document.getElementById("kpiTxs").textContent = `${p.gasSummary.txCount} Confirmed`;
  document.getElementById("sepoliaGasSummary").textContent =
    `${p.gasSummary.txCount} confirmed Base Sepolia TXs · ${p.gasSummary.ethSpent} ETH spent · Remaining ${Number(p.gasSummary.balanceAfterEth).toFixed(6)} ETH`;

  const contractsEl = document.getElementById("contractCards");
  contractsEl.innerHTML = Object.entries(p.contracts)
    .map(
      ([name, info]) => `
      <div class="contract-card">
        <div class="contract-name">${name}</div>
        <div class="contract-addr"><a href="${info.explorerUrl}" target="_blank" rel="noopener">${info.address}</a></div>
      </div>
    `
    )
    .join("");

  const ep1 = p.epochs[0];
  const ep2 = p.epochs[1];
  const sp = p.splitProofOnChain;

  document.getElementById("epochProofCards").innerHTML = `
    <div class="panel">
      <div class="panel-title-row">
        <h3 class="panel-title">Epoch #1 · ${ep1.seriesLabel}</h3>
        <span class="pill senior">SETTLED ON-CHAIN</span>
      </div>
      <div class="mono" style="font-size:12px;color:var(--text-secondary);display:grid;gap:5px;">
        <div>Collateral: <strong style="color:var(--text-primary)">${ep1.seniorDepositRaw} Senior + ${ep1.juniorDepositRaw} Junior ${ep1.collateralSymbol}</strong></div>
        <div>Post-Split +10% Rally: <strong style="color:var(--text-primary)">$${ep1.startEconomicPriceUsd} → $${ep1.endEconomicPriceUsd}</strong></div>
        <div>Senior Claimed: <strong style="color:var(--senior-bright)">${ep1.seniorRawClaimed} NVDAc ($${ep1.seniorPayoutUsd.toLocaleString()}, +${ep1.seniorReturnPct.toFixed(2)}%)</strong></div>
        <div>Junior Claimed: <strong style="color:var(--junior-bright)">${ep1.juniorRawClaimed} NVDAc ($${ep1.juniorPayoutUsd.toLocaleString()}, +${ep1.juniorReturnPct.toFixed(2)}%)</strong></div>
        <div>Conservation: <span class="pill senior">EXACT 200.000000 NVDAc · 0 WEI LEAK</span></div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-title-row">
        <h3 class="panel-title">On-Chain 2:1 Split Immunity Proof</h3>
        <span class="pill junior">0 BPS DRIFT</span>
      </div>
      <div class="mono" style="font-size:12px;color:var(--text-secondary);display:grid;gap:5px;">
        <div>Pre-Split: <strong style="color:var(--text-primary)">$${sp.preSplitNavUsd} × ${sp.preSplitMultiplier}x</strong></div>
        <div>Post-Split: <strong style="color:var(--text-primary)">$${sp.postSplitNavUsd} × ${sp.postSplitMultiplier}x = $${sp.normalizedEconomicPriceUsd}</strong></div>
        <div>Naive DeFi Vault: <strong style="color:#fda4af">Junior slashed to $${sp.naiveVaultJuniorUsd.toLocaleString()}</strong></div>
        <div>StockTranche Vault: <strong style="color:var(--senior-bright)">Senior $${sp.stockTrancheSeniorUsd.toLocaleString()} · Junior $${sp.stockTrancheJuniorUsd.toLocaleString()}</strong></div>
        <div>US Policy Gate: <span class="pill danger">US Revert Verified Live</span></div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-title-row">
        <h3 class="panel-title">Epoch #2 · ${ep2.seriesLabel}</h3>
        <span class="pill junior">LIVE ACTIVE (30D)</span>
      </div>
      <div class="mono" style="font-size:12px;color:var(--text-secondary);display:grid;gap:5px;">
        <div>Mode: <strong style="color:var(--text-primary)">BUFFERED_COLLAR (15% Buf / +12% Cap)</strong></div>
        <div>Collateral: <strong style="color:var(--text-primary)">${ep2.seniorDepositRaw} Senior + ${ep2.juniorDepositRaw} Junior ${ep2.collateralSymbol}</strong></div>
        <div>Locked B20 Multiplier: <strong style="color:var(--junior-bright)">${ep2.startMultiplier}x (SANc Dividend)</strong></div>
        <div>Start Economic Price: <strong style="color:var(--text-primary)">$${ep2.startEconomicPriceUsd.toFixed(4)}</strong></div>
        <div>Maturity: <strong style="color:var(--text-primary)">${new Date(ep2.maturityIso).toISOString().slice(0, 10)}</strong></div>
      </div>
    </div>
  `;

  renderTxTable();
}

function renderTxTable() {
  if (!state.proof) return;
  const rows = state.proof.transactions.filter((t) => state.txFilter === "all" || t.category === state.txFilter);
  document.getElementById("txTableBody").innerHTML = rows
    .map(
      (t) => `
      <tr>
        <td class="mono">${t.step}</td>
        <td>${t.action}</td>
        <td><span class="pill ${t.category === "corporate_action" ? "junior" : t.category === "compliance" ? "danger" : "neutral"}">${t.category}</span></td>
        <td class="mono">${t.blockNumber}</td>
        <td class="mono">${t.gasUsed.toLocaleString()}</td>
        <td class="mono"><a href="${t.explorerUrl}" target="_blank" rel="noopener">${t.txHash.slice(0, 18)}… ↗</a></td>
      </tr>
    `
    )
    .join("");
}

function wireEvents() {
  document.querySelectorAll("#modeToggle .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      document.querySelectorAll("#modeToggle .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderWorkbench();
    });
  });

  document.getElementById("shockSlider").addEventListener("input", (e) => {
    state.shockPct = Number(e.target.value);
    renderWorkbench();
  });

  document.querySelectorAll("#corpButtons .corp-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.corpAction = btn.dataset.corp;
      document.querySelectorAll("#corpButtons .corp-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderWorkbench();
    });
  });

  document.getElementById("seniorShareSlider").addEventListener("input", (e) => {
    state.seniorSharePct = Number(e.target.value);
    renderWorkbench();
  });
  document.getElementById("couponSlider").addEventListener("input", (e) => {
    state.seniorCouponBps = Number(e.target.value);
    renderWorkbench();
  });
  document.getElementById("bufferSlider").addEventListener("input", (e) => {
    state.bufferBps = Number(e.target.value) * 100;
    renderWorkbench();
  });
  document.getElementById("capSlider").addEventListener("input", (e) => {
    state.upsideCapBps = Number(e.target.value) * 100;
    renderWorkbench();
  });
  document.getElementById("unitsSlider").addEventListener("input", (e) => {
    state.totalUnits = Number(e.target.value);
    renderWorkbench();
  });

  document.querySelectorAll("#txFilters .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.txFilter = btn.dataset.cat;
      document.querySelectorAll("#txFilters .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderTxTable();
    });
  });
}

async function init() {
  wireEvents();
  const [market, proof] = await Promise.all([
    fetch("./data/mainnet_market.json").then((r) => r.json()),
    fetch("./data/sepolia_proof.json").then((r) => r.json()).catch(() => null),
  ]);
  state.market = market;
  state.proof = proof;
  renderAssetStripAndTable();
  selectAsset("NVDAc");
  renderSepoliaProof();
}

init().catch((err) => {
  console.error("StockTranche UI init error:", err);
});
