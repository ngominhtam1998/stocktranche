# StockTranche — Base Builder Quest: Stocks Maxxing Season Submission Package

## Submission Metadata
- **Project Name:** StockTranche
- **Track:** Track 3 — **Programmable Stock Markets** (`$20,000` Base USDC pool + Partner pools)
- **One-Line Tagline:** Corporate-action-immune Senior/Junior equity tranches and buffered collar notes built natively for Coinbase's B20 tokenized stock standard on Base.
- **Live Interactive App (GitHub Pages):** https://ngominhtam1998.github.io/stocktranche/
- **Public GitHub Repository:** https://github.com/ngominhtam1998/stocktranche
- **Base Sepolia Deployment Ledger:** https://github.com/ngominhtam1998/stocktranche/blob/main/DEPLOYMENTS.md
- **Network Architecture:** Read-only Base Mainnet (`8453`) B20 & Chainlink NAV telemetry + Live Base Sepolia (`84532`) testnet structured-tranche protocol (32 confirmed transactions, strictly `$0` mainnet trading, on-chain non-US PolicyRegistry gating).

---

## Application Form Copy (Track 3: Programmable Stock Markets)

### Problem
Coinbase's B20 tokenized stocks on Base (`100` live B20 equities, `14` Chainlink NAV feeds) represent corporate actions—such as stock splits (`SNDKc` at `8.00x`) and reinvested dividends (`PMc` at `1.5588x`, `SANc` at `1.010571x`, `NVDAc`, `GOOGLc`, `METAc`)—via an on-chain `multiplier`.

Generic DeFi structured vaults (tranches, option vaults, buffered notes) break immediately on B20 equities because they read raw share NAV without multiplier normalization. A routine `2:1` or `8:1` stock split cuts raw Chainlink NAV by `50%` to `87.5%`, causing naive vaults to misread the split as a crash, falsely wipe out Junior capital, trigger knock-ins, and impair Senior principal.

### Solution — StockTranche
**StockTranche** is a B20-native programmable structured-equity protocol on Base with two composable institutional payoff primitives:
1. **Waterfall Tranche (`stSNR` + `stJNR`):** Senior holders earn a protected fixed epoch coupon (`+50 bps` / ~6% APY) shielded by a 100% Junior-funded first-loss buffer; Junior holders capture leveraged residual equity upside plus reinvested dividend-multiplier alpha.
2. **Buffered Collar Note (`BUFFERED_COLLAR`):** Senior holders get a defined downside shield (e.g., `15%` buffer) funded by selling upside beyond a defined cap (`+12%`) to Junior underwriters.

Every epoch snapshots **multiplier-normalized economic value** (`economicPrice = chainlinkNav * b20Multiplier / 1e18`), mathematically guaranteeing **exact `0 wei` (`0.00 bps`) split distortion**, **exact `0 wei` waterfall conservation** (`seniorPayout + juniorPayout == totalVaultValue`), and **non-US compliance enforcement** via `TranchePolicyRegistry` (`US` strictly reverts on-chain).

### Technical Verification & Live Base Sepolia Proof
- **Foundry Test Suite:** `35/35` PASS (`0` compiler warnings) — 30 unit tests + 4 fuzz tests (`1,024` randomized runs) + 2 stateful invariants (`2,048` randomized handler calls, `0` reverts) proving exact conservation, solvency across multi-user pro-rata claims, `2:1`/`8:1` split invariance, and US-block enforcement.
- **Node Engine Parity Suite:** `12/12` PASS verifying bit-for-bit BigInt math parity with Solidity alongside live Base Mainnet B20 + Chainlink `latestRoundData()` telemetry (`100` B20 tokens, `14` NAV feeds, `8` active non-1.0x multipliers).
- **Live Base Sepolia (`84532`) Proof (`32` Confirmed TXs, `0.000044664 ETH` total gas):**
  - `TranchePolicyRegistry`: `0x3c350fc59abe36fde8099c2a09eaf0d23c6ec8dd`
  - `EquityNavFeedOracle`: `0x8ce8f256ccc83ee9b114b26407f158db0f886f21`
  - `B20CollateralEquity (NVDAc)`: `0xa82E504DAd4A440Da618b2a78EEEd9D48c296b2f`
  - `B20CollateralEquity (SANc)`: `0xbDc305Daa9995843E78C5b1204407C8f3e78B646`
  - `StockTrancheEngine`: `0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8`
  - Live `2:1` corporate-action split executed on-chain during Epoch #1 (`NVDAc`): `compareNaiveVsNormalized` proved naive vault wiped Junior to `$0.00` while StockTranche preserved `0 bps` drift (`Senior $14,784.88`, `Junior $14,637.76`).
  - Epoch #1 settled after real wall-clock maturity (`+10%` post-split rally): Senior claimed `+0.50%` (`91.363636 NVDAc`), Junior claimed `+19.50%` (`108.636364 NVDAc`), `200.000000 NVDAc` conserved to the last wei.
  - Epoch #2 (`SANc-BufferedCollar-30D-Live`, `15%` buffer / `+12%` cap) locked & ACTIVE on Base Sepolia for judges to inspect.

### Compliance Statement (Official Rules §6.6)
StockTranche is strictly a read-only Base Mainnet telemetry workbench paired with a Base Sepolia (`chainId 84532`) educational testnet protocol. No real-money trading, brokerage, or US-person participation is enabled. `TranchePolicyRegistry` enforces non-US jurisdiction attestation at the smart-contract layer and permanently blocks `"US"` addresses (verified on-chain).

---

## X / Twitter Post Copy (`@buildonbase`)

> Generic DeFi tranches break on tokenized stocks the moment a `2:1` or `8:1` split hits.
>
> Meet **StockTranche** — our Track 3 entry for @buildonbase Stocks Maxxing Season (`Programmable Stock Markets`):
>
> - B20-native Senior (`stSNR`) & Junior (`stJNR`) equity tranches + Buffered Collar notes
> - Prices every vault on multiplier-normalized economic value (`Chainlink NAV × B20 multiplier / 1e18`) — exact `0.00 bps` drift on `SNDKc` (`8x`), `PMc` (`1.56x`), `SANc` (`1.01x`), & `NVDAc` splits/dividends
> - `35/35` Foundry unit/fuzz/invariant tests + `32` live Base Sepolia proof TXs (including a live on-chain `2:1` split where a naive vault wipes Junior to `$0` while StockTranche preserves 100% capital!)
> - Non-US PolicyRegistry enforced on-chain (`US` strictly reverts; Base Sepolia testnet + read-only Mainnet telemetry)
>
> Live interactive payoff workbench: https://ngominhtam1998.github.io/stocktranche/  
> Code & BaseScan proofs: https://github.com/ngominhtam1998/stocktranche  
> #BuildOnBase #StocksMaxxing

---

## 90-Second Demo Video Script

- **0:00–0:15 — The Hook (Why DeFi Structured Products Break on B20 Stocks):**
  - Open https://ngominhtam1998.github.io/stocktranche/.
  - Point to the live Base Mainnet B20 stats (`100` B20 tokens, `14` Chainlink NAV feeds, `8` active non-1.0x multipliers including `SNDKc` at `8.00x` and `SANc` at `1.0106x`).
  - *"If you drop Coinbase's B20 tokenized stocks into a generic DeFi tranche or covered-call vault, a routine stock split drops raw Chainlink NAV by 50% to 87.5% — falsely wiping out Junior investors."*
- **0:15–0:40 — Interactive Payoff Workbench & Corporate-Action Split Stress Test:**
  - Select `NVDAc`, drag the Underlying Return Shock slider from `-40%` (show Sovereign Emerald `stSNR` flat & 100% protected while Bullion Gold `stJNR` absorbs first-loss) to `+30%` (show `stJNR` capturing nearly 2x leveraged equity upside).
  - Click **`2:1 Stock Split`** and **`8:1 SNDKc Split`** toggle: point to the coral dashed Naive DeFi line crashing Junior to `-100%` (`$0.00`), while StockTranche's B20-normalized Senior and Junior curves stay completely unchanged (`0.00%` distortion) with `0 wei` waterfall conservation.
  - Switch mode to **`Buffered Collar Note`** on `TSLAc` / `SANc` to show the `15%` downside shield + `+12%` sold call wing!
- **0:40–1:10 — Live Base Sepolia (`84532`) On-Chain Proof Explorer:**
  - Scroll to the **Verified Base Sepolia On-Chain Proof Explorer** (`32` confirmed TXs).
  - Highlight the 5 deployed contracts, the verified on-chain `US` address revert on `TranchePolicyRegistry`, and click a BaseScan Sepolia TX link (`Epoch #1` live `2:1` split + settlement + `claimSenior`/`claimJunior` proving exact `+0.50%` Senior / `+19.50%` Junior payouts and `200.000000 NVDAc` conservation).
  - Show **Epoch #2 (`SANc-BufferedCollar-30D-Live`)** currently `ACTIVE` on Base Sepolia for judges to inspect directly.
- **1:10–1:30 — Engineering Rigor & Close:**
  - Briefly show terminal running `forge test --root contracts -vv` (`35/35` PASS including `1,024` fuzz runs and `2,048` invariant calls) and `node --test engine/tranche.test.mjs` (`12/12` PASS).
  - *"StockTranche brings corporate-action-immune structured equity markets natively to Base's B20 standard. Non-US testnet only, MIT licensed, live now."*
