# StockTranche — Live Base Sepolia (`chainId 84532`) Deployments & On-Chain Proof

> **Deployed & Verified Live:** `2026-11-30T13:42:22.088Z`  
> **Network:** Base Sepolia (`chainId 84532`, RPC `https://sepolia.base.org`)  
> **Deployer:** [`0x338eE75b063883A23BFC1b8928a0b282df9C864C`](https://sepolia.basescan.org/address/0x338eE75b063883A23BFC1b8928a0b282df9C864C)  
> **Total Confirmed Transactions:** `32` | **Total Gas:** `7,857,245` | **ETH Spent:** `0.000044664 ETH` (Remaining: `0.000777290350464717 ETH`)  
> **Non-US Compliance Gate:** US address `0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC` strictly reverts `UsJurisdictionBlocked()` on-chain (verified live via `eth_call`).

## Deployed Contracts

| Contract | Base Sepolia Address | Base Mainnet Reference | Explorer |
| --- | --- | --- | --- |
| `TranchePolicyRegistry` | `0x3c350fc59abe36fde8099c2a09eaf0d23c6ec8dd` | Non-US Compliance Gate | [View on BaseScan](https://sepolia.basescan.org/address/0x3c350fc59abe36fde8099c2a09eaf0d23c6ec8dd) |
| `EquityNavFeedOracle` | `0x8ce8f256ccc83ee9b114b26407f158db0f886f21` | Chainlink AggregatorV3 Mirror | [View on BaseScan](https://sepolia.basescan.org/address/0x8ce8f256ccc83ee9b114b26407f158db0f886f21) |
| `B20CollateralEquity` (`NVDAc`) | `0xa82E504DAd4A440Da618b2a78EEEd9D48c296b2f` | `0xb20000000000000000000078ee7ce2fE4908108C` | [View on BaseScan](https://sepolia.basescan.org/address/0xa82E504DAd4A440Da618b2a78EEEd9D48c296b2f) |
| `B20CollateralEquity` (`SANc`) | `0xbDc305Daa9995843E78C5b1204407C8f3e78B646` | `0xB20000000000000000000017BB66E9301E913A99` | [View on BaseScan](https://sepolia.basescan.org/address/0xbDc305Daa9995843E78C5b1204407C8f3e78B646) |
| `StockTrancheEngine` | `0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8` | Core Two-Tranche Vault | [View on BaseScan](https://sepolia.basescan.org/address/0x183482cdB908Bd6a08Fc4b52271d02FCbE7598E8) |

## Live On-Chain Proof Highlights

### 1. Live `2:1` Corporate-Action Split Immunity (`NVDAc` Epoch #1)
- Pre-Split: Chainlink NAV `$147.0341` × Multiplier `1.000538x` = Economic Price `$147.1132`
- Post-Split (`2:1`): Chainlink NAV `$73.51705` × Multiplier `2.001076x` = Economic Price `$147.1132` (**exact `0 bps` economic drift!**)
- **Naive DeFi Vault (no B20 multiplier):** Falsely sees `-50%` crash -> Senior `$14703.41`, Junior crushed to `$0`!
- **StockTranche B20-Normalized:** Senior `$14784.88` (`+0.50%`), Junior fully intact at `$14637.76`!

### 2. Epoch #1 Settled Waterfall Distribution (`NVDAc-Waterfall-Proof-01`)
- Collateral: `100.00 NVDAc` Senior (`stSNR`) + `100.00 NVDAc` Junior (`stJNR`) = `200.00 NVDAc`
- Settlement at post-split `+10.00%` rally (`$80.86875 × 2.001076x = $161.8245`):
  - **Senior (`stSNR`) Claimed:** `91.363636 NVDAc` (`$14784.88`, exact **`+0.50%`** protected coupon)
  - **Junior (`stJNR`) Claimed:** `108.636364 NVDAc` (`$17580.03`, **`+19.50%`** leveraged equity residual)
  - **Exact Conservation:** `seniorRaw + juniorRaw == 200.000000 NVDAc` (`0 wei` leak!)

### 3. Epoch #2 Active Live for Judge Inspection (`SANc-BufferedCollar-30D-Live`)
- Mode: `BUFFERED_COLLAR` (**`15.00%` Downside Buffer** / **`+12.00%` Upside Cap**), `500 SANc` Senior + `500 SANc` Junior locked at live `1.010571x` B20 dividend multiplier
- State: `ACTIVE` until `2026-12-30T13:42:06.000Z`

## Full Confirmed Base Sepolia Transaction Log

| # | Action | Block | Gas Used | BaseScan TX |
| --- | --- | --- | --- | --- |
| 1 | Deploy TranchePolicyRegistry | `65618809` | `672,618` | [`0xca90028efbb2…`](https://sepolia.basescan.org/tx/0xca90028efbb250082aa80985d7eafd6c71966a06f2801bfb225cc0e561c6533e) |
| 2 | Deploy EquityNavFeedOracle | `65618914` | `659,733` | [`0x37796aab3e87…`](https://sepolia.basescan.org/tx/0x37796aab3e871486fa2bb0b0b5247cf97e22e286adbccd04fb8fd01a68b08c03) |
| 3 | Deploy B20CollateralEquity (NVDAc) | `65620315` | `930,569` | [`0x94ea17fdb93f…`](https://sepolia.basescan.org/tx/0x94ea17fdb93f73e3adc3f4fe6382ee6f0a578d52c898d842940d6b49a44b3567) |
| 4 | Deploy B20CollateralEquity (SANc) | `65620348` | `930,593` | [`0x6d5c96269a69…`](https://sepolia.basescan.org/tx/0x6d5c96269a69dd81098871cc5be87e0c792557de2d3d7b09c54b9d62a3049f9c) |
| 5 | Deploy StockTrancheEngine | `65620382` | `2,078,404` | [`0xa8bdeab93dba…`](https://sepolia.basescan.org/tx/0xa8bdeab93dbaa1e95ff2995d28592e4a440c7e7a5559479ecb396108d811df8f) |
| 6 | Authorize StockTrancheEngine on EquityNavFeedOracle | `65620431` | `47,798` | [`0x34d44e035b9f…`](https://sepolia.basescan.org/tx/0x34d44e035b9fb9691cd4c167064bb4c93fe4e88c0e9093ad68cbe1d313c06964) |
| 7 | Exempt StockTrancheEngine custody on NVDAc | `65620460` | `47,888` | [`0x74ed25c7d0a1…`](https://sepolia.basescan.org/tx/0x74ed25c7d0a1ea16023b149dd8170a5d42c0d61adc6d370c0fc407c2434c2510) |
| 8 | Exempt StockTrancheEngine custody on SANc | `65620479` | `47,888` | [`0xda97fa754d9d…`](https://sepolia.basescan.org/tx/0xda97fa754d9dd12ceb7782887ee87b13c37091476222141d00a833736449f5e4) |
| 9 | Attest Non-US Participants (SG & GB) on TranchePolicyRegistry | `65620500` | `123,504` | [`0x26b2c2e9ba5e…`](https://sepolia.basescan.org/tx/0x26b2c2e9ba5e831df7f8a7d6458152fc5cd8ba6b04e42e466a4105403bf1489b) |
| 10 | Flag Restricted US Address on TranchePolicyRegistry (Non-US Gate Proof) | `65620525` | `49,594` | [`0x88697ed6a2b9…`](https://sepolia.basescan.org/tx/0x88697ed6a2b9c28d9a731beee8007711c85637136898a75ae55997c74a1368f2) |
| 11 | Configure NVDAc Chainlink Mirror Feed on Oracle | `65620586` | `93,419` | [`0xb6d0ea5d2a7e…`](https://sepolia.basescan.org/tx/0xb6d0ea5d2a7e9a27d67646c5237e1827617b1cfe827d3a776fea4063a35222f2) |
| 12 | Configure SANc Reference NAV Feed on Oracle | `65620610` | `93,179` | [`0xd6e4373cd03b…`](https://sepolia.basescan.org/tx/0xd6e4373cd03b825cff6340c1bfe1119b06f86e5ca25a492108dc88010c216835) |
| 13 | Sync Live Base Mainnet NVDAc NAV ($147.0341) | `65620632` | `95,292` | [`0xf65ef8056138…`](https://sepolia.basescan.org/tx/0xf65ef8056138d8c9d18385f924d088aed844b169a8084870558dba6d9417ce0c) |
| 14 | Sync SANc Reference NAV ($10.0000) | `65620649` | `95,268` | [`0x2b2531c4f1fe…`](https://sepolia.basescan.org/tx/0x2b2531c4f1fee96d2e7ff26c48d01871ae6048b2ca00cea89c80d9b97db6c137) |
| 15 | Mint 200.00 NVDAc B20 Testnet Collateral | `65620684` | `82,783` | [`0xdc499d0a71d7…`](https://sepolia.basescan.org/tx/0xdc499d0a71d77f3092f8f0a6c025a7a718986c8d4695b635e6d2d09fa83aa0dc) |
| 16 | Approve StockTrancheEngine for 200.00 NVDAc | `65620724` | `46,150` | [`0x4bb3aca5caf1…`](https://sepolia.basescan.org/tx/0x4bb3aca5caf1ec0203e4500faa84120cd67aa82e9aa2e16929b33049db39ba90) |
| 17 | Mint 1,000.00 SANc B20 Testnet Collateral | `65620763` | `82,783` | [`0x33d9b499ac03…`](https://sepolia.basescan.org/tx/0x33d9b499ac03d09577fa41cb50bda62801c8e1e6eb40311dd61d5582c9964e83) |
| 18 | Approve StockTrancheEngine for 1,000.00 SANc | `65620785` | `46,150` | [`0x9c8b5a4954af…`](https://sepolia.basescan.org/tx/0x9c8b5a4954af3c920246b7556befeb0c5342536b2358a2de7f06a830d8c3cf33) |
| 19 | Open Epoch #1: NVDAc Senior/Junior Waterfall (+50 bps Senior Coupon) | `65620802` | `124,515` | [`0x846e2c6564c0…`](https://sepolia.basescan.org/tx/0x846e2c6564c0f185bc437dc4afda35ea6ac6fbf175f8a520b4cec05da63021af) |
| 20 | Epoch #1: Deposit 100.00 NVDAc into Senior Tranche (stSNR) | `65620815` | `124,811` | [`0x2cd49ba219e1…`](https://sepolia.basescan.org/tx/0x2cd49ba219e10135aaf9fc7957e11c22d74a78f026a1176972e548cd71a80049) |
| 21 | Epoch #1: Deposit 100.00 NVDAc into Junior Tranche (stJNR) | `65620830` | `97,990` | [`0x4e435cfc8dc7…`](https://sepolia.basescan.org/tx/0x4e435cfc8dc74ddbc012cb4e0249640a05ea114186007a9807426373e78594f8) |
| 22 | Epoch #1: Lock Start NAV & B20 Multiplier Snapshot | `65620842` | `193,433` | [`0x23521130b1e4…`](https://sepolia.basescan.org/tx/0x23521130b1e4596ff96496214944ebbd4660e4815881511ccb11c001c0b813b2) |
| 23 | Apply LIVE 2:1 Corporate-Action Split on NVDAc (Multiplier 1.000538x -> 2.001076x) | `65620855` | `32,004` | [`0xc150353a2ee6…`](https://sepolia.basescan.org/tx/0xc150353a2ee66d8ded0ffbc1e2ced68e44ccb4bedcc1a6874252322dbb479210) |
| 24 | Update NVDAc Post-Split NAV ($73.51705 — Exact 2:1 Split) | `65620867` | `43,992` | [`0x2f20bdb81275…`](https://sepolia.basescan.org/tx/0x2f20bdb81275349737b63531768467efc1a1097e7deca5624cdb6893e7f8107f) |
| 25 | Update NVDAc Settlement NAV ($80.86875 = Post-Split +10% Rally) | `65621195` | `43,992` | [`0x3da1559090aa…`](https://sepolia.basescan.org/tx/0x3da1559090aabd251474f64bd558d31a38ab36cbc63aac8482b07568d435d3f2) |
| 26 | Epoch #1: Settle NVDAc Waterfall on Multiplier-Normalized Economic Price | `65621227` | `263,791` | [`0xfa9cdcdcd4a2…`](https://sepolia.basescan.org/tx/0xfa9cdcdcd4a23656c5ce45516647533564de7d9513fdf617421c48d32aeaa7b6) |
| 27 | Epoch #1: Claim Senior Tranche (stSNR) Exact Protected +50 bps Payout | `65621249` | `103,602` | [`0x281fd4b05e47…`](https://sepolia.basescan.org/tx/0x281fd4b05e47b0e91b278d74b9a9d9af7a8c48f0c315040ccc941d3769faaa62) |
| 28 | Epoch #1: Claim Junior Tranche (stJNR) Leveraged Residual Payout | `65621267` | `81,757` | [`0xd8e9a9d3c04a…`](https://sepolia.basescan.org/tx/0xd8e9a9d3c04aff05f0481885d2af7cf9925f45bb667aa2ed339f208fedaacec8) |
| 29 | Open Epoch #2: SANc Buffered Collar Note (15% Downside Buffer / +12% Upside Cap, 30D) | `65621306` | `107,511` | [`0x4c6f21bff2b1…`](https://sepolia.basescan.org/tx/0x4c6f21bff2b1be2a4639acd84dfc3ca51a5bba600810ac57657a0447d8c70587) |
| 30 | Epoch #2: Deposit 500.00 SANc into Senior Buffered Note | `65621324` | `124,811` | [`0xcfe27a00dc04…`](https://sepolia.basescan.org/tx/0xcfe27a00dc048a9899fb38f1b652d87f77b2caccb6d9cf1b2f08a195fff14c2f) |
| 31 | Epoch #2: Deposit 500.00 SANc into Junior Collar Underwriter | `65621341` | `97,990` | [`0x98778b5d463c…`](https://sepolia.basescan.org/tx/0x98778b5d463c16858b98b992d1b7a6b0deaa50e2a33d82defc35734f42ad04a5) |
| 32 | Epoch #2: Lock LIVE Active 30-Day SANc Buffered Collar Epoch | `65621359` | `193,433` | [`0xaf4ee24d50cd…`](https://sepolia.basescan.org/tx/0xaf4ee24d50cd6c66fb9d3b55848c9bea68e4d3ba95d80069df7670ffcae3b5f8) |
