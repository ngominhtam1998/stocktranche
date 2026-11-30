# StockTranche — Base Builder Quest: Stocks Maxxing Season Submission Package

## Submission Metadata
- **Project Name:** StockTranche
- **Track:** Track 3 — **Programmable Stock Markets** (`$20,000` Base USDC pool + Partner pools)
- **One-Line Tagline:** Corporate-action-immune Senior/Junior equity tranches and buffered collar notes built natively for Coinbase's B20 tokenized stock standard on Base.
- **Live Interactive App (GitHub Pages):** https://ngominhtam1998.github.io/stocktranche/
- **90-Second 1080p Broadcast Demo Video (`1920x1080 @ 30fps`, `94.03s`, `36.74 MiB`, `-14.0 LUFS`):**
  - **Direct MP4 (GitHub Release `v1.0.0`):** https://github.com/ngominhtam1998/stocktranche/releases/download/v1.0.0/stocktranche_demo_90s.mp4
  - **GitHub Release Page:** https://github.com/ngominhtam1998/stocktranche/releases/tag/v1.0.0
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

## 90-Second Broadcast Demo Video (Published & Gate-3 QA Verified)

- **Direct MP4 Download (GitHub Release `v1.0.0`):** https://github.com/ngominhtam1998/stocktranche/releases/download/v1.0.0/stocktranche_demo_90s.mp4
- **Release Page:** https://github.com/ngominhtam1998/stocktranche/releases/tag/v1.0.0
- **Broadcast Specs:** `1920x1080 @ 30fps` (`H.264 High / yuv420p bt709`), `AAC 48kHz stereo` (`192 kbps`), `94.03s` duration, `36.74 MiB` (`< 40 MB` X native ready), `0.0000s` A/V sync delta, `-14.0 LUFS` integrated loudness, `-1.4 dBFS` true peak.
- **Reproducible Generator:** [`demo_video/build_demo_video.py`](demo_video/build_demo_video.py) (`$0.00` local headless Chrome CDP + FREE Microsoft Edge TTS `en-US-BrianMultilingualNeural` + 2-pass linear FFmpeg `loudnorm`).

### Chapter Breakdown (94s)
- **0:00–0:17 — `01 · B20 Split Crisis`:** Live Base Mainnet B20 multipliers (`SNDKc 8.00x`, `PMc 1.56x`, `SANc 1.0106x`) + live `ngominhtam1998.github.io/stocktranche/` hero, KPIs & 13-asset selector.
- **0:17–0:48 — `02 · Payoff Workbench`:** Interactive `NVDAc 2:1` & `SNDKc 8:1` split-invariance stress tests (coral dashed Naive DeFi crushing Junior to `$0.00 / -100%` vs StockTranche preserving exact `$14,784.88` Senior & `$14,637.76` Junior at `0.00 bps` drift & `0 wei` leak) + `SANc (1.0106x)` Buffered Collar Note (`15%` downside shield / `+12%` sold call cap).
- **0:48–1:07 — `03 · Live On-Chain Proofs`:** Base Mainnet B20 Structured Series Matrix (`100` B20 tokens, `14` Chainlink NAV feeds, `8` active multipliers) + Base Sepolia (`84532`) Proof Explorer (`5` deployed contracts, `32` confirmed TXs, Epoch #1 settled `200.000000 NVDAc` exact conservation, Epoch #2 `SANc-BufferedCollar-30D-Live` active).
- **1:07–1:22 — `04 · Compliance & Audits`:** On-chain `TranchePolicyRegistry` `UsJurisdictionBlocked()` revert + BaseScan Sepolia TX ledger + `35/35` Foundry (`3,072` fuzz & invariant calls, `0` reverts) and `12/12` Node BigInt parity test verification.
- **1:22–1:34 — `05 · Live Links`:** Live workbench URL, MIT GitHub repo, Base Sepolia Engine address, and Non-US testnet compliance disclosure.
