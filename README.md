# StockTranche — B20-Native Structured Equity Tranches on Base

[![Base Builder Quest](https://img.shields.io/badge/Base%20Stocks%20Maxxing-Track%203%3A%20Programmable%20Stock%20Markets-d4a843)](#)
[![Foundry Tests](https://img.shields.io/badge/Foundry%20Tests-35%2F35%20PASS-10b981)](#testing--verification)
[![Node Parity Tests](https://img.shields.io/badge/Node%20Parity-12%2F12%20PASS-10b981)](#testing--verification)
[![Base Sepolia Live](https://img.shields.io/badge/Base%20Sepolia-32%20Confirmed%20TXs-34d399)](./DEPLOYMENTS.md)

**Live Demo (GitHub Pages):** https://ngominhtam1998.github.io/stocktranche/  
**Base Sepolia Deployments & Proof Ledger:** [DEPLOYMENTS.md](./DEPLOYMENTS.md)  
**Hackathon Submission Package:** [SUBMISSION.md](./SUBMISSION.md)

> **Non-US Compliance & Testnet Notice:** StockTranche displays read-only Base Mainnet B20 tokenized stock and Chainlink NAV telemetry paired with a Base Sepolia (`chainId 84532`) testnet structured-tranche protocol. Real-money trading and US-person access are strictly disabled — `TranchePolicyRegistry` enforces on-chain non-US eligibility and permanently reverts `US` and unattested addresses.

---

## Why StockTranche Exists (The B20 Corporate-Action Problem)

Generic DeFi structured-product vaults (tranches, covered calls, buffered notes, option vaults) **break on Coinbase B20 tokenized stocks** because corporate actions continuously adjust the B20 `multiplier` while shifting raw share NAV:

- **`SNDKc` (Sandisk on Base Mainnet):** live `8.00x` corporate-action multiplier!
- **`PMc` (Philip Morris):** live `1.558821x` corporate-action multiplier!
- **`SANc` (Banco Santander):** live `1.010571x` reinvested-dividend multiplier!
- **`NVDAc`, `GOOGLc`, `METAc`:** live dividend-reinvestment multipliers (`> 1.00x`)!

When a `2:1` or `8:1` stock split cuts raw Chainlink share NAV by `-50%` or `-87.5%`, a **naive DeFi structured vault** interprets the split as a market crash — falsely wiping out Junior tranche capital (`$0.00`), triggering knock-ins, and impairing Senior principal!

**StockTranche** solves this natively at the EVM protocol layer by pricing every epoch, principal snapshot, payoff curve, and settlement waterfall strictly on **multiplier-normalized economic value**:

```solidity
economicPrice = FullMath.mulDiv(chainlinkNav8, b20Multiplier18, 1e18);
totalVaultUsd = FullMath.mulDiv(totalRawUnits, economicPrice, 1e8);
```

- A `2:1` split (`nav / 2`, `multiplier * 2`) or `8:1` split (`nav / 8`, `multiplier * 8`) produces **exact `0 wei` (`0.00 bps`) economic distortion** and **zero false junior liquidations**.
- Reinvested dividends (`SANc`, `NVDAc`, `GOOGLc`, `METAc`) automatically compound inside economic value and flow cleanly through the waterfall into Junior residual alpha.

---

## Smart Contract Architecture (`contracts/src/`)

| Contract | Responsibility | Base Sepolia (`84532`) |
| --- | --- | --- |
| `TranchePolicyRegistry.sol` | On-chain non-US jurisdiction attestation registry; permanently blocks `"US"` and unattested accounts on mint, transfer, deposit, and claim | [`0x3c350fc59abe36fde8099c2a09eaf0d23c6ec8dd`](https://sepolia.basescan.org/address/0x3c350fc59abe36fde8099c2a09eaf0d23c6ec8dd) |
| `EquityNavFeedOracle.sol` | Chainlink `AggregatorV3Interface`-compatible NAV feed oracle with staleness guards and immutable `lockStartNav` / `lockEndNav` epoch snapshots | [`0x8ce8f256ccc83ee9b114b26407f158db0f886f21`](https://sepolia.basescan.org/address/0x8ce8f256ccc83ee9b114b26407f158db0f886f21) |
| `B20CollateralEquity.sol` | B20-compliant ERC-20 (`decimals = 8`, `1e18` `multiplier`, `applyMultiplier`, `effectiveValue`, `economicPrice`, PolicyRegistry transfer hook) | `NVDAc`: [`0xa82E504D...8c296b2f`](https://sepolia.basescan.org/address/0xa82E504DAd4A440Da618b2a78EEEd9D48c296b2f) · `SANc`: [`0xbDc305Da...3e78B646`](https://sepolia.basescan.org/address/0xbDc305Daa9995843E78C5b1204407C8f3e78B646) |
| `StockTrancheEngine.sol` | Programmable two-tranche equity vault supporting **Waterfall Tranche** (`stSNR` protected fixed coupon + `stJNR` first-loss leveraged equity) and **Buffered Collar Note** (`stSNR` downside buffer + upside cap + `stJNR` sold call-wing underwriter) with exact conservation (`seniorPayout + juniorPayout == totalVaultUsd`, `seniorRaw + juniorRaw == totalRaw`) | [`0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8`](https://sepolia.basescan.org/address/0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8) |
| `FullMath.sol` | Overflow-safe 512-bit `mulDiv` library (zero external dependencies) | Library |

---

## Live On-Chain Proof on Base Sepolia (`32` Confirmed TXs)

- **On-Chain `2:1` Split Proof (`NVDAc` Epoch #1):**
  - Pre-split `$147.0341 × 1.000538x = $147.1132` → Post-split `$73.51705 × 2.001076x = $147.1132` (**exact `0 bps` economic drift**).
  - `compareNaiveVsNormalized(...)` live on Base Sepolia proved a naive DeFi vault wipes Junior to **`$0.00`** while **StockTranche** keeps Senior (`$14,784.88`) and Junior (`$14,637.76`) completely intact.
- **Epoch #1 Settled (`NVDAc-Waterfall-Proof-01`):**
  - Settled legitimately after wall-clock maturity at post-split `+10.00%` rally (`$161.8245` normalized economic price).
  - Senior claimed `91.363636 NVDAc` (`$14,784.88`, exact **`+0.50%`** protected coupon); Junior claimed `108.636364 NVDAc` (`$17,580.03`, **`+19.50%`** leveraged residual). Exact `200.000000 NVDAc` conservation (`0 wei` leak).
- **Epoch #2 Live & Active (`SANc-BufferedCollar-30D-Live`):**
  - `500 SANc` Senior + `500 SANc` Junior locked for 30 days (`15%` downside buffer / `+12%` upside cap) at live `1.010571x` SANc dividend multiplier.

See full TX table & BaseScan links in [DEPLOYMENTS.md](./DEPLOYMENTS.md).

---

## Quick Start & Verification

```bash
# 1. Run full Foundry unit + fuzz (1,024 trials) + stateful invariant (2,048 calls) suite
forge test --root contracts -vv

# 2. Refresh live Base Mainnet B20 & Chainlink NAV telemetry
node engine/fetch_and_price.mjs

# 3. Run Node BigInt parity tests against Solidity math
node --test engine/tranche.test.mjs

# 4. Preview web workbench locally
npx serve web
```

---

## License

MIT License — see [LICENSE](./LICENSE).
