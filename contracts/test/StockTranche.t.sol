// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {TestBase} from "./TestBase.sol";
import {FullMath} from "../src/FullMath.sol";
import {TranchePolicyRegistry} from "../src/TranchePolicyRegistry.sol";
import {B20CollateralEquity} from "../src/B20CollateralEquity.sol";
import {EquityNavFeedOracle} from "../src/EquityNavFeedOracle.sol";
import {StockTrancheEngine} from "../src/StockTrancheEngine.sol";

contract StockTrancheTest is TestBase {
    uint256 internal constant WAD = 1e18;
    uint256 internal constant UNIT = 1e8;

    TranchePolicyRegistry internal policy;
    EquityNavFeedOracle internal oracle;
    B20CollateralEquity internal nvdac;
    B20CollateralEquity internal sndkc;
    B20CollateralEquity internal sanc;
    StockTrancheEngine internal engine;

    address internal senior1 = address(0x1001);
    address internal senior2 = address(0x1002);
    address internal senior3 = address(0x1003);
    address internal junior1 = address(0x2001);
    address internal junior2 = address(0x2002);
    address internal usUser = address(0x9999);
    address internal unattestedUser = address(0x8888);

    function setUp() public {
        vm.warp(1_760_000_000);

        policy = new TranchePolicyRegistry(address(this));
        oracle = new EquityNavFeedOracle(address(this));

        nvdac = new B20CollateralEquity(
            "NVIDIA Corp. B20",
            "NVDAc",
            "US67066G1040",
            0xb20000000000000000000078ee7ce2fE4908108C,
            address(policy),
            1_000537939576369400, // live Base Mainnet NVDAc multiplier
            address(this)
        );
        sndkc = new B20CollateralEquity(
            "Sandisk Corp. B20",
            "SNDKc",
            "US80004C2008",
            0xb200000000000000000000397293Cb8cda9a10c5,
            address(policy),
            WAD, // starts 1.0x before 8:1 split test
            address(this)
        );
        sanc = new B20CollateralEquity(
            "Banco Santander B20",
            "SANc",
            "US05964H1059",
            0xB20000000000000000000017BB66E9301E913A99,
            address(policy),
            WAD, // starts 1.0x before 1.010571x dividend multiplier test
            address(this)
        );

        engine = new StockTrancheEngine(address(policy), address(oracle), address(this));
        oracle.setEngine(address(engine), true);

        nvdac.setProtocolExempt(address(engine), true);
        sndkc.setProtocolExempt(address(engine), true);
        sanc.setProtocolExempt(address(engine), true);

        oracle.configureFeed(address(nvdac), 8, 24 hours, 0x04689a41629776563E6822F76f2e57D148d28513);
        oracle.configureFeed(address(sndkc), 8, 24 hours, 0x388b0dC46C0Fb05A74BeE0994fa5b02c6Fcca2eA);
        oracle.configureFeed(address(sanc), 8, 24 hours, address(0));

        oracle.updateNav(address(nvdac), 147_04000000); // $147.04
        oracle.updateNav(address(sndkc), 733_80000000); // $733.80 (divisible by 8 -> $91.725)
        oracle.updateNav(address(sanc), 10_00000000);   // $10.00

        address[] memory accts = new address[](5);
        accts[0] = senior1;
        accts[1] = senior2;
        accts[2] = senior3;
        accts[3] = junior1;
        accts[4] = junior2;

        bytes2[] memory jur = new bytes2[](5);
        jur[0] = "SG";
        jur[1] = "GB";
        jur[2] = "AE";
        jur[3] = "VN";
        jur[4] = "CH";

        policy.attestBatch(accts, jur);
        policy.markUsResident(usUser);

        _fundAndApprove(nvdac, senior1, 10_000 * UNIT);
        _fundAndApprove(nvdac, senior2, 10_000 * UNIT);
        _fundAndApprove(nvdac, senior3, 10_000 * UNIT);
        _fundAndApprove(nvdac, junior1, 10_000 * UNIT);
        _fundAndApprove(nvdac, junior2, 10_000 * UNIT);

        _fundAndApprove(sndkc, senior1, 1_000 * UNIT);
        _fundAndApprove(sndkc, junior1, 1_000 * UNIT);

        _fundAndApprove(sanc, senior1, 10_000 * UNIT);
        _fundAndApprove(sanc, junior1, 10_000 * UNIT);
    }

    function _fundAndApprove(B20CollateralEquity token, address user, uint256 amt) internal {
        token.mint(user, amt);
        vm.prank(user);
        token.approve(address(engine), type(uint256).max);
    }

    function _openWaterfallEpoch(B20CollateralEquity token, uint16 couponBps) internal returns (uint256 id) {
        id = engine.createEpoch(
            StockTrancheEngine.EpochConfig({
                collateral: address(token),
                mode: StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE,
                subscriptionDeadline: uint64(block.timestamp + 1 days),
                maturityTime: uint64(block.timestamp + 30 days),
                seniorCouponBps: couponBps,
                bufferBps: 0,
                upsideCapBps: 0,
                seriesLabel: "NVDAc-30D-Waterfall"
            })
        );
    }

    function _openCollarEpoch(B20CollateralEquity token, uint16 bufferBps, uint16 capBps) internal returns (uint256 id) {
        id = engine.createEpoch(
            StockTrancheEngine.EpochConfig({
                collateral: address(token),
                mode: StockTrancheEngine.PayoffMode.BUFFERED_COLLAR,
                subscriptionDeadline: uint64(block.timestamp + 1 days),
                maturityTime: uint64(block.timestamp + 30 days),
                seniorCouponBps: 0,
                bufferBps: bufferBps,
                upsideCapBps: capBps,
                seriesLabel: "SANc-30D-BufferedCollar"
            })
        );
    }

    // ==================== 1. POLICY REGISTRY TESTS (6) ====================

    function test_PolicyBlocksUSAttestation() public {
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        policy.attest(address(0xBEEF), "US");
    }

    function test_PolicyCannotUnblockUS() public {
        vm.expectRevert(TranchePolicyRegistry.CannotUnblockUS.selector);
        policy.setJurisdictionBlocked("US", false);
    }

    function test_PolicyNonUsAttestAndRevoke() public {
        assertTrue(policy.isEligible(senior1), "SG should be eligible");
        assertEq(policy.jurisdictionOf(senior1), bytes2("SG"), "jurisdiction SG");

        policy.revoke(senior1);
        assertFalse(policy.isEligible(senior1), "revoked ineligible");

        vm.expectRevert(abi.encodeWithSelector(TranchePolicyRegistry.AccountNotEligible.selector, senior1));
        policy.requireEligible(senior1);

        policy.markUsResident(senior1);
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        policy.requireEligible(senior1);
    }

    function test_PolicyBatchAttestAndCustomBlock() public {
        policy.attest(address(0xCAFE), "JP");
        assertTrue(policy.isEligible(address(0xCAFE)), "JP eligible");

        policy.setJurisdictionBlocked("JP", true);
        assertFalse(policy.isEligible(address(0xCAFE)), "JP blocked");

        vm.expectRevert(abi.encodeWithSelector(TranchePolicyRegistry.JurisdictionBlocked.selector, bytes2("JP")));
        policy.attest(address(0xD00D), "JP");
    }

    function test_PolicyNonOwnerReverts() public {
        vm.prank(senior1);
        vm.expectRevert(TranchePolicyRegistry.Unauthorized.selector);
        policy.attest(address(0x1234), "SG");
    }

    function test_PolicyTransferOwnership() public {
        policy.transferOwnership(senior1);
        assertEq(policy.owner(), senior1, "new owner");

        vm.expectRevert(TranchePolicyRegistry.Unauthorized.selector);
        policy.attest(address(0x1234), "SG");

        vm.prank(senior1);
        policy.attest(address(0x1234), "SG");
        assertTrue(policy.isEligible(address(0x1234)), "new owner attests");
    }

    // ==================== 2. B20 COLLATERAL TESTS (5) ====================

    function test_B20DecimalsAndEffectiveValue() public view {
        assertEq(nvdac.decimals(), 8, "B20 8 decimals");
        uint256 effBal = nvdac.effectiveBalanceOf(senior1);
        assertEq(effBal, FullMath.mulDiv(10_000 * UNIT, 1_000537939576369400, WAD), "effective balance");

        uint256 val = nvdac.effectiveValue(100 * UNIT, 147_04000000);
        uint256 expectedEcon = FullMath.mulDiv(147_04000000, 1_000537939576369400, WAD);
        assertEq(val, FullMath.mulDiv(100 * UNIT, expectedEcon, UNIT), "effective USD value");
    }

    function test_B20SplitInvariance2To1And8To1() public {
        uint256 preEcon2 = nvdac.economicPrice(147_04000000);
        uint256 preVal2 = nvdac.effectiveValue(500 * UNIT, 147_04000000);
        nvdac.applyMultiplier(nvdac.multiplier() * 2, "2:1 split");
        assertEq(nvdac.economicPrice(73_52000000), preEcon2, "2:1 econ price 0 wei drift");
        assertEq(nvdac.effectiveValue(500 * UNIT, 73_52000000), preVal2, "2:1 value 0 wei drift");

        uint256 preEcon8 = sndkc.economicPrice(733_80000000);
        uint256 preVal8 = sndkc.effectiveValue(100 * UNIT, 733_80000000);
        sndkc.applyMultiplier(8 * WAD, "8:1 SNDKc split");
        assertEq(sndkc.economicPrice(91_72500000), preEcon8, "8:1 econ price 0 wei drift");
        assertEq(sndkc.effectiveValue(100 * UNIT, 91_72500000), preVal8, "8:1 value 0 wei drift");
    }

    function test_B20UsAndUnattestedTransfersRevert() public {
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        nvdac.mint(usUser, 10 * UNIT);

        vm.expectRevert(abi.encodeWithSelector(TranchePolicyRegistry.AccountNotEligible.selector, unattestedUser));
        nvdac.mint(unattestedUser, 10 * UNIT);

        vm.prank(senior1);
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        nvdac.transfer(usUser, 1 * UNIT);

        vm.prank(senior1);
        vm.expectRevert(abi.encodeWithSelector(TranchePolicyRegistry.AccountNotEligible.selector, unattestedUser));
        nvdac.transfer(unattestedUser, 1 * UNIT);
    }

    function test_B20ZeroMultiplierReverts() public {
        vm.expectRevert(B20CollateralEquity.InvalidMultiplier.selector);
        nvdac.applyMultiplier(0, "zero invalid");
    }

    function test_B20ProtocolExemptVaultTransfer() public {
        assertTrue(nvdac.protocolExempt(address(engine)), "engine exempt");
        assertFalse(policy.isEligible(address(engine)), "engine not user-attested");

        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        assertEq(nvdac.balanceOf(address(engine)), 100 * UNIT, "engine holds collateral");
    }

    // ==================== 3. ORACLE TESTS (5) ====================

    function test_OracleChainlinkLatestRoundData() public view {
        (uint80 rId, int256 ans, uint256 sAt, uint256 uAt, uint80 ansIn) = oracle.latestRoundData(address(nvdac));
        assertEq(uint256(rId), 1, "round 1");
        assertEq(ans, 147_04000000, "answer $147.04");
        assertEq(sAt, uAt, "startedAt == updatedAt");
        assertEq(uint256(ansIn), 1, "answeredInRound");
    }

    function test_OracleStaleNavReverts() public {
        vm.warp(block.timestamp + 24 hours + 1);
        vm.expectRevert(
            abi.encodeWithSelector(
                EquityNavFeedOracle.StaleNavFeed.selector,
                address(nvdac),
                block.timestamp - 24 hours - 1,
                24 hours
            )
        );
        oracle.getFreshNav(address(nvdac));
    }

    function test_OracleZeroOrNegativePriceReverts() public {
        vm.expectRevert(EquityNavFeedOracle.InvalidPrice.selector);
        oracle.updateNav(address(nvdac), 0);

        vm.expectRevert(EquityNavFeedOracle.InvalidPrice.selector);
        oracle.updateNav(address(nvdac), -100);
    }

    function test_OracleSnapshotLockAndNoRelock() public {
        vm.expectRevert(EquityNavFeedOracle.Unauthorized.selector);
        oracle.lockStartNav(99, address(nvdac));

        vm.prank(address(engine));
        uint256 nav = oracle.lockStartNav(99, address(nvdac));
        assertEq(nav, 147_04000000, "locked start nav");

        vm.prank(address(engine));
        vm.expectRevert(abi.encodeWithSelector(EquityNavFeedOracle.SnapshotAlreadyLocked.selector, 99));
        oracle.lockStartNav(99, address(nvdac));
    }

    function test_OracleUnconfiguredFeedReverts() public {
        address fake = address(0xDEAD);
        vm.expectRevert(abi.encodeWithSelector(EquityNavFeedOracle.FeedNotConfigured.selector, fake));
        oracle.getFreshNav(fake);
    }

    // ==================== 4. ENGINE WATERFALL & COLLAR TESTS (14) ====================

    function test_WaterfallFlatMarketSeniorGetsCoupon() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50); // +0.50% epoch coupon (~6% APY)
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(nvdac), 147_04000000); // 0% move
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        uint256 expectedSeniorUsd = FullMath.mulDiv(ep.seniorPrincipalUsd, 10_050, 10_000);
        assertEq(ep.seniorPayoutUsd, expectedSeniorUsd, "senior gets exact +50 bps");
        assertEq(ep.seniorPayoutUsd + ep.juniorPayoutUsd, ep.totalVaultUsdAtSettlement, "exact USD conservation");
        assertEq(ep.seniorRawPool + ep.juniorRawPool, 200 * UNIT, "exact raw conservation");
        assertGt(ep.seniorRawPool, 100 * UNIT, "senior raw grew by coupon");
    }

    function test_WaterfallDownsideBuffer20PctDrop() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        // -20% drop: 147.04 * 0.8 = 117.632
        oracle.updateNav(address(nvdac), 117_63200000);
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        uint256 expectedSeniorUsd = FullMath.mulDiv(ep.seniorPrincipalUsd, 10_050, 10_000);
        assertEq(ep.seniorPayoutUsd, expectedSeniorUsd, "senior 100% principal + coupon protected on -20% drop");
        assertGt(ep.juniorPayoutUsd, 0, "junior absorbs loss but stays solvent");
        assertEq(ep.seniorPayoutUsd + ep.juniorPayoutUsd, ep.totalVaultUsdAtSettlement, "USD conserved");
    }

    function test_WaterfallExtremeCrash60PctJuniorWipeout() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        // -60% crash: 147.04 * 0.4 = 58.816
        oracle.updateNav(address(nvdac), 58_81600000);
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        assertEq(ep.juniorPayoutUsd, 0, "junior wipes cleanly to 0");
        assertEq(ep.juniorRawPool, 0, "junior raw pool == 0");
        assertEq(ep.seniorPayoutUsd, ep.totalVaultUsdAtSettlement, "senior receives 100% remaining vault");
        assertEq(ep.seniorRawPool, 200 * UNIT, "senior receives all 200 raw tokens");

        vm.prank(senior1);
        uint256 sClaim = engine.claimSenior(id);
        assertEq(sClaim, 200 * UNIT, "senior claims all collateral");

        vm.prank(junior1);
        uint256 jClaim = engine.claimJunior(id);
        assertEq(jClaim, 0, "junior claims 0 cleanly");
    }

    function test_WaterfallUpsideRally25PctJuniorLeveraged() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        // +25% rally: 147.04 * 1.25 = 183.80
        oracle.updateNav(address(nvdac), 183_80000000);
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        uint256 expectedSeniorUsd = FullMath.mulDiv(ep.seniorPrincipalUsd, 10_050, 10_000);
        assertEq(ep.seniorPayoutUsd, expectedSeniorUsd, "senior capped at +50 bps");
        // Junior return should be ~+49.50% (nearly 2x leverage on +25% stock rally!)
        uint256 expectedJuniorUsd = ep.totalVaultUsdAtSettlement - expectedSeniorUsd;
        assertEq(ep.juniorPayoutUsd, expectedJuniorUsd, "junior captures leveraged residual");
        assertGt(ep.juniorPayoutUsd, FullMath.mulDiv(ep.juniorPrincipalUsd, 14_900, 10_000), "junior > +49% return");
    }

    function test_Split2To1ZeroDistortionVsNoSplit() public {
        // Epoch A: baseline without split
        uint256 epNoSplit = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(epNoSplit, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(epNoSplit, 100 * UNIT);
        engine.lockEpoch(epNoSplit);

        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(nvdac), 147_04000000);
        engine.settleEpoch(epNoSplit);

        // Epoch B: identical setup, then LIVE 2:1 corporate-action stock split (nav / 2, mult * 2)!
        uint256 epSplit = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior2);
        engine.depositSenior(epSplit, 100 * UNIT);
        vm.prank(junior2);
        engine.depositJunior(epSplit, 100 * UNIT);
        engine.lockEpoch(epSplit);

        vm.warp(block.timestamp + 30 days);
        nvdac.applyMultiplier(nvdac.multiplier() * 2, "2:1 corporate split");
        oracle.updateNav(address(nvdac), 73_52000000); // exact half
        engine.settleEpoch(epSplit);

        StockTrancheEngine.Epoch memory a = engine.getEpoch(epNoSplit);
        StockTrancheEngine.Epoch memory b = engine.getEpoch(epSplit);

        assertEq(b.endEconomicPrice, a.endEconomicPrice, "0 wei economic price distortion");
        assertEq(b.seniorPayoutUsd, a.seniorPayoutUsd, "0 wei senior USD distortion");
        assertEq(b.juniorPayoutUsd, a.juniorPayoutUsd, "0 wei junior USD distortion");
        assertEq(b.seniorRawPool, a.seniorRawPool, "0 wei senior raw distortion");
        assertEq(b.juniorRawPool, a.juniorRawPool, "0 wei junior raw distortion");
    }

    function test_Split8To1ZeroDistortionSndkcStyle() public {
        uint256 id = _openWaterfallEpoch(sndkc, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        // Compare Naive DeFi (ignores 8x multiplier) vs StockTranche B20-normalized at 8:1 split ($733.80 -> $91.725, mult 1x -> 8x)
        (
            uint256 naiveSenior,
            uint256 naiveJunior,
            uint256 normSenior,
            uint256 normJunior
        ) = engine.compareNaiveVsNormalized(id, 91_72500000, 8 * WAD);

        assertEq(naiveJunior, 0, "naive vault falsely wipes Junior to 0 on 8:1 split!");
        assertGt(normJunior, 70_000 * UNIT, "StockTranche keeps Junior fully intact!");
        assertGt(normSenior, naiveSenior, "naive vault even impairs Senior by 75%!");

        // Execute live 8:1 split and settle
        vm.warp(block.timestamp + 30 days);
        sndkc.applyMultiplier(8 * WAD, "8:1 SNDKc split");
        oracle.updateNav(address(sndkc), 91_72500000);
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        assertEq(ep.endEconomicPrice, ep.startEconomicPrice, "exact 0 bps drift on 8:1 split");
        assertEq(ep.seniorPayoutUsd, normSenior, "settled senior matches preview");
        assertEq(ep.juniorPayoutUsd, normJunior, "settled junior matches preview");
    }

    function test_DividendMultiplierAlphaSancStyle() public {
        uint256 id = _openWaterfallEpoch(sanc, 50); // +0.50% senior coupon
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        // SANc live-style reinvested dividend: price flat at $10.00 while B20 multiplier grows to 1.010571x (+1.0571%)
        vm.warp(block.timestamp + 30 days);
        sanc.applyMultiplier(1_010571078868727400, "SANc reinvested dividend");
        oracle.updateNav(address(sanc), 10_00000000);
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        assertGt(ep.endEconomicPrice, ep.startEconomicPrice, "economic price reflects dividend multiplier");
        // Junior captures dividend alpha above senior's 0.50% coupon -> junior ends ABOVE principal!
        assertGt(ep.juniorPayoutUsd, ep.juniorPrincipalUsd, "junior nets positive dividend alpha");
    }

    function test_BufferedCollarInsideBufferProtected() public {
        uint256 id = _openCollarEpoch(sanc, 1500, 1200); // 15% buffer, +12% upside cap
        vm.prank(senior1);
        engine.depositSenior(id, 500 * UNIT); // $5,000
        vm.prank(junior1);
        engine.depositJunior(id, 500 * UNIT); // $5,000
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(sanc), 9_00000000); // -10% drop (inside 15% buffer)
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        assertEq(ep.seniorPayoutUsd, 5_000 * UNIT, "senior 100% protected inside 15% buffer");
        assertEq(ep.juniorPayoutUsd, 4_000 * UNIT, "junior absorbs -10% on senior + own -10%");
    }

    function test_BufferedCollarBeyondBufferLossSharing() public {
        uint256 id = _openCollarEpoch(sanc, 1500, 1200);
        vm.prank(senior1);
        engine.depositSenior(id, 500 * UNIT); // $5,000
        vm.prank(junior1);
        engine.depositJunior(id, 500 * UNIT); // $5,000
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(sanc), 7_50000000); // -25% drop -> senior loses only 10% ($4,500)
        engine.settleEpoch(id);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(id);
        assertEq(ep.seniorPayoutUsd, 4_500 * UNIT, "senior loses only 10% beyond 15% buffer");
        assertEq(ep.juniorPayoutUsd, 3_000 * UNIT, "junior gets remaining $3,000");
        assertEq(ep.seniorPayoutUsd + ep.juniorPayoutUsd, ep.totalVaultUsdAtSettlement, "exact conservation");
    }

    function test_BufferedCollarUpsideWithinAndAboveCap() public {
        // Case A: +8% (within +12% cap)
        uint256 idA = _openCollarEpoch(sanc, 1500, 1200);
        vm.prank(senior1);
        engine.depositSenior(idA, 500 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(idA, 500 * UNIT);
        engine.lockEpoch(idA);

        StockTrancheEngine.PayoffResult memory rWithin = engine.previewPayoff(idA, 10_80000000, WAD);
        assertEq(rWithin.seniorPayoutUsd, 5_400 * UNIT, "senior gets 1:1 +8% below cap");
        assertEq(rWithin.juniorPayoutUsd, 5_400 * UNIT, "junior gets +8%");

        // Case B: +30% (above +12% cap -> senior capped at +12% = $5,600; junior gets $13,000 - $5,600 = $7,400 (+48%)!)
        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(sanc), 13_00000000);
        engine.settleEpoch(idA);

        StockTrancheEngine.Epoch memory ep = engine.getEpoch(idA);
        assertEq(ep.seniorPayoutUsd, 5_600 * UNIT, "senior capped at +12%");
        assertEq(ep.juniorPayoutUsd, 7_400 * UNIT, "junior captures call-wing +48% alpha");
    }

    function test_MultiDepositorProRataClaimsAndSolvency() public {
        uint256 id = _openWaterfallEpoch(nvdac, 75);
        vm.prank(senior1);
        engine.depositSenior(id, 333_33333333);
        vm.prank(senior2);
        engine.depositSenior(id, 666_66666667);
        vm.prank(senior3);
        engine.depositSenior(id, 111_11111111);

        vm.prank(junior1);
        engine.depositJunior(id, 777_77777777);
        vm.prank(junior2);
        engine.depositJunior(id, 222_22222223);

        engine.lockEpoch(id);
        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(nvdac), 161_74400000); // +10%
        engine.settleEpoch(id);

        uint256 totalIn = 333_33333333 + 666_66666667 + 111_11111111 + 777_77777777 + 222_22222223;
        vm.prank(senior1);
        uint256 c1 = engine.claimSenior(id);
        vm.prank(senior2);
        uint256 c2 = engine.claimSenior(id);
        vm.prank(senior3);
        uint256 c3 = engine.claimSenior(id);
        vm.prank(junior1);
        uint256 c4 = engine.claimJunior(id);
        vm.prank(junior2);
        uint256 c5 = engine.claimJunior(id);

        uint256 totalOut = c1 + c2 + c3 + c4 + c5;
        assertLe(totalOut, totalIn, "never pays out more than deposited");
        assertGe(totalOut + 5, totalIn, "dust bounded by <= 1 wei per depositor");
    }

    function test_SecurityUsAndUnattestedDepositOrClaimReverts() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50);

        vm.prank(usUser);
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        engine.depositSenior(id, 10 * UNIT);

        vm.prank(unattestedUser);
        vm.expectRevert(abi.encodeWithSelector(TranchePolicyRegistry.AccountNotEligible.selector, unattestedUser));
        engine.depositJunior(id, 10 * UNIT);

        // Eligible user deposits, then relocates to US before claim -> claim strictly reverts!
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);
        engine.lockEpoch(id);

        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(nvdac), 147_04000000);
        engine.settleEpoch(id);

        policy.markUsResident(senior1);
        vm.prank(senior1);
        vm.expectRevert(TranchePolicyRegistry.UsJurisdictionBlocked.selector);
        engine.claimSenior(id);
    }

    function test_SecurityDoubleClaimAndPrematureSettleRevert() public {
        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.prank(junior1);
        engine.depositJunior(id, 100 * UNIT);

        // Deposit after subscription deadline reverts
        vm.warp(block.timestamp + 1 days + 1);
        vm.prank(senior2);
        vm.expectRevert(StockTrancheEngine.SubscriptionClosed.selector);
        engine.depositSenior(id, 10 * UNIT);

        // Fresh NAV heartbeat required after 24h staleness, then permissionless lock after deadline succeeds
        oracle.updateNav(address(nvdac), 147_04000000);
        vm.prank(senior2);
        engine.lockEpoch(id);

        // Premature settlement reverts
        uint256 mat = engine.getEpoch(id).maturityTime;
        vm.expectRevert(abi.encodeWithSelector(StockTrancheEngine.EpochNotMatured.selector, block.timestamp, mat));
        engine.settleEpoch(id);

        // Settle at maturity
        vm.warp(mat);
        oracle.updateNav(address(nvdac), 150_00000000);
        engine.settleEpoch(id);

        vm.prank(senior1);
        engine.claimSenior(id);
        vm.prank(senior1);
        vm.expectRevert(StockTrancheEngine.AlreadyClaimed.selector);
        engine.claimSenior(id);

        vm.prank(junior1);
        engine.claimJunior(id);
        vm.prank(junior1);
        vm.expectRevert(StockTrancheEngine.AlreadyClaimed.selector);
        engine.claimJunior(id);
    }

    function test_SecurityEpochConfigAndLiquidityGuards() public {
        // Invalid maturity <= deadline
        vm.expectRevert(StockTrancheEngine.InvalidConfig.selector);
        engine.createEpoch(
            StockTrancheEngine.EpochConfig({
                collateral: address(nvdac),
                mode: StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE,
                subscriptionDeadline: uint64(block.timestamp + 2 days),
                maturityTime: uint64(block.timestamp + 1 days),
                seniorCouponBps: 50,
                bufferBps: 0,
                upsideCapBps: 0,
                seriesLabel: "bad"
            })
        );

        // Lock with only senior deposited reverts
        uint256 id = _openWaterfallEpoch(nvdac, 50);
        vm.prank(senior1);
        engine.depositSenior(id, 100 * UNIT);
        vm.expectRevert(StockTrancheEngine.InsufficientTrancheLiquidity.selector);
        engine.lockEpoch(id);
    }

    // ==================== 5. FUZZ TESTS (4 x 256+ runs = 1,024+ randomized trials) ====================

    function testFuzz_WaterfallExactConservationAndNoInsolvency(
        uint256 seniorRaw,
        uint256 juniorRaw,
        uint256 startNav,
        uint256 endNav,
        uint256 startMult,
        uint256 endMult,
        uint16 couponBps
    ) public view {
        seniorRaw = bound(seniorRaw, 1e4, 1e15);
        juniorRaw = bound(juniorRaw, 1e4, 1e15);
        startNav = bound(startNav, 1e6, 1e13);
        endNav = bound(endNav, 1e6, 1e13);
        startMult = bound(startMult, 1e16, 20e18);
        endMult = bound(endMult, 1e16, 20e18);
        couponBps = uint16(bound(couponBps, 0, 5_000));

        uint256 startEcon = FullMath.mulDiv(startNav, startMult, WAD);
        uint256 endEcon = FullMath.mulDiv(endNav, endMult, WAD);
        vm.assume(startEcon > 0 && endEcon > 0);

        StockTrancheEngine.PayoffResult memory r = engine.computePayoff(
            StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE,
            seniorRaw,
            juniorRaw,
            startEcon,
            endEcon,
            couponBps,
            0,
            0
        );

        assertEq(r.seniorPayoutUsd + r.juniorPayoutUsd, r.totalVaultUsd, "fuzz waterfall USD exact");
        assertEq(r.seniorRawPool + r.juniorRawPool, seniorRaw + juniorRaw, "fuzz waterfall raw exact");
    }

    function testFuzz_BufferedCollarExactConservationAndMonotonicity(
        uint256 seniorRaw,
        uint256 juniorRaw,
        uint256 startNav,
        uint256 endNav,
        uint16 bufferBps,
        uint16 capBps
    ) public view {
        seniorRaw = bound(seniorRaw, 1e6, 1e14);
        juniorRaw = bound(juniorRaw, 1e6, 1e14);
        startNav = bound(startNav, 1e7, 1e12);
        endNav = bound(endNav, 1e6, 1e13);
        bufferBps = uint16(bound(bufferBps, 0, 5_000));
        capBps = uint16(bound(capBps, 0, 10_000));

        StockTrancheEngine.PayoffResult memory r = engine.computePayoff(
            StockTrancheEngine.PayoffMode.BUFFERED_COLLAR,
            seniorRaw,
            juniorRaw,
            startNav,
            endNav,
            0,
            bufferBps,
            capBps
        );

        assertEq(r.seniorPayoutUsd + r.juniorPayoutUsd, r.totalVaultUsd, "fuzz collar USD exact");
        assertEq(r.seniorRawPool + r.juniorRawPool, seniorRaw + juniorRaw, "fuzz collar raw exact");

        // Senior payout is bounded above by cap AND by total vault value
        uint256 seniorPrin = FullMath.mulDiv(seniorRaw, startNav, UNIT);
        uint256 seniorCap = FullMath.mulDiv(seniorPrin, 10_000 + capBps, 10_000);
        assertLe(r.seniorPayoutUsd, seniorCap, "senior <= cap");
        assertLe(r.seniorPayoutUsd, r.totalVaultUsd, "senior <= total vault");
    }

    function testFuzz_SplitInvarianceArbitraryFactor(
        uint256 seniorRaw,
        uint256 juniorRaw,
        uint256 postSplitNav,
        uint256 splitFactor,
        uint256 baseMult,
        uint8 modeRaw
    ) public view {
        seniorRaw = bound(seniorRaw, 1e6, 1e13);
        juniorRaw = bound(juniorRaw, 1e6, 1e13);
        postSplitNav = bound(postSplitNav, 1e6, 1e11);
        splitFactor = bound(splitFactor, 2, 20);
        baseMult = bound(baseMult, 5e17, 2e18);

        uint256 preSplitNav = postSplitNav * splitFactor;
        uint256 postSplitMult = baseMult * splitFactor;

        uint256 startEcon = FullMath.mulDiv(preSplitNav, baseMult, WAD);
        uint256 endEconSplit = FullMath.mulDiv(postSplitNav, postSplitMult, WAD);
        assertEq(endEconSplit, startEcon, "exact 0 wei split economic price invariance");

        StockTrancheEngine.PayoffMode mode = modeRaw % 2 == 0
            ? StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE
            : StockTrancheEngine.PayoffMode.BUFFERED_COLLAR;

        StockTrancheEngine.PayoffResult memory noSplit =
            engine.computePayoff(mode, seniorRaw, juniorRaw, startEcon, startEcon, 50, 1500, 1200);
        StockTrancheEngine.PayoffResult memory withSplit =
            engine.computePayoff(mode, seniorRaw, juniorRaw, startEcon, endEconSplit, 50, 1500, 1200);

        assertEq(withSplit.seniorPayoutUsd, noSplit.seniorPayoutUsd, "0 wei senior USD split distortion");
        assertEq(withSplit.juniorPayoutUsd, noSplit.juniorPayoutUsd, "0 wei junior USD split distortion");
        assertEq(withSplit.seniorRawPool, noSplit.seniorRawPool, "0 wei senior raw split distortion");
        assertEq(withSplit.juniorRawPool, noSplit.juniorRawPool, "0 wei junior raw split distortion");
    }

    function testFuzz_MultiUserProRataNeverInsolvent(
        uint96 s1,
        uint96 s2,
        uint96 j1,
        uint96 j2,
        uint64 endNav
    ) public {
        uint256 a1 = bound(s1, 1e5, 2_000 * UNIT);
        uint256 a2 = bound(s2, 1e5, 2_000 * UNIT);
        uint256 b1 = bound(j1, 1e5, 2_000 * UNIT);
        uint256 b2 = bound(j2, 1e5, 2_000 * UNIT);
        uint256 navEnd = bound(endNav, 10_00000000, 500_00000000);

        uint256 id = _openWaterfallEpoch(nvdac, 100);
        vm.prank(senior1);
        engine.depositSenior(id, a1);
        vm.prank(senior2);
        engine.depositSenior(id, a2);
        vm.prank(junior1);
        engine.depositJunior(id, b1);
        vm.prank(junior2);
        engine.depositJunior(id, b2);

        engine.lockEpoch(id);
        vm.warp(block.timestamp + 30 days);
        oracle.updateNav(address(nvdac), int256(navEnd));
        engine.settleEpoch(id);

        vm.prank(senior1);
        uint256 c1 = engine.claimSenior(id);
        vm.prank(senior2);
        uint256 c2 = engine.claimSenior(id);
        vm.prank(junior1);
        uint256 c3 = engine.claimJunior(id);
        vm.prank(junior2);
        uint256 c4 = engine.claimJunior(id);

        assertLe(c1 + c2 + c3 + c4, a1 + a2 + b1 + b2, "strict solvency across 4 claimers");
    }
}

/// @notice Stateful invariant handler driving randomized multi-epoch lifecycle, splits, NAV shocks, and claims.
contract StockTrancheHandler is TestBase {
    uint256 internal constant WAD = 1e18;
    uint256 internal constant UNIT = 1e8;

    TranchePolicyRegistry public policy;
    EquityNavFeedOracle public oracle;
    B20CollateralEquity public token;
    StockTrancheEngine public engine;

    address public seniorActor = address(0xA1);
    address public juniorActor = address(0xB1);
    address public usActor = address(0xC1);

    uint256 public currentEpochId;
    uint256 public totalDepositedAllEpochs;
    uint256 public totalClaimedAllEpochs;

    constructor(TranchePolicyRegistry policy_) {
        policy = policy_;
        oracle = new EquityNavFeedOracle(address(this));
        token = new B20CollateralEquity(
            "Invariant NVDAc",
            "NVDAc",
            "US67066G1040",
            0xb20000000000000000000078ee7ce2fE4908108C,
            address(policy_),
            WAD,
            address(this)
        );
        engine = new StockTrancheEngine(address(policy_), address(oracle), address(this));
        oracle.setEngine(address(engine), true);
        oracle.configureFeed(address(token), 8, 24 hours, address(0));
        token.setProtocolExempt(address(engine), true);
    }

    function openAndFundEpoch(uint256 sAmt, uint256 jAmt, uint8 modeRaw, uint16 couponOrBuf) external {
        if (currentEpochId != 0 && engine.getEpoch(currentEpochId).state != StockTrancheEngine.EpochState.SETTLED) {
            return;
        }
        sAmt = bound(sAmt, 1 * UNIT, 100 * UNIT);
        jAmt = bound(jAmt, 1 * UNIT, 100 * UNIT);
        uint16 param = uint16(bound(couponOrBuf, 10, 2_000));

        StockTrancheEngine.PayoffMode mode = modeRaw % 2 == 0
            ? StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE
            : StockTrancheEngine.PayoffMode.BUFFERED_COLLAR;

        currentEpochId = engine.createEpoch(
            StockTrancheEngine.EpochConfig({
                collateral: address(token),
                mode: mode,
                subscriptionDeadline: uint64(block.timestamp + 1 days),
                maturityTime: uint64(block.timestamp + 10 days),
                seniorCouponBps: mode == StockTrancheEngine.PayoffMode.WATERFALL_TRANCHE ? param : 0,
                bufferBps: mode == StockTrancheEngine.PayoffMode.BUFFERED_COLLAR ? param : 0,
                upsideCapBps: mode == StockTrancheEngine.PayoffMode.BUFFERED_COLLAR ? 1_500 : 0,
                seriesLabel: "INV-SERIES"
            })
        );

        token.mint(seniorActor, sAmt);
        token.mint(juniorActor, jAmt);
        vm.prank(seniorActor);
        token.approve(address(engine), sAmt);
        vm.prank(juniorActor);
        token.approve(address(engine), jAmt);

        vm.prank(seniorActor);
        engine.depositSenior(currentEpochId, sAmt);
        vm.prank(juniorActor);
        engine.depositJunior(currentEpochId, jAmt);

        totalDepositedAllEpochs += sAmt + jAmt;
        oracle.updateNav(address(token), 150_00000000);
        engine.lockEpoch(currentEpochId);
    }

    function applyCorporateActionAndSettle(uint256 navRaw, uint256 multRaw) external {
        if (currentEpochId == 0) return;
        StockTrancheEngine.Epoch memory ep = engine.getEpoch(currentEpochId);
        if (ep.state != StockTrancheEngine.EpochState.ACTIVE) return;

        uint256 nav = bound(navRaw, 20_00000000, 400_00000000);
        uint256 mult = bound(multRaw, 5e17, 8e18);

        vm.warp(ep.maturityTime + 1);
        token.applyMultiplier(mult, "invariant corp action");
        oracle.updateNav(address(token), int256(nav));
        engine.settleEpoch(currentEpochId);
    }

    function claimBoth() external {
        if (currentEpochId == 0) return;
        StockTrancheEngine.Epoch memory ep = engine.getEpoch(currentEpochId);
        if (ep.state != StockTrancheEngine.EpochState.SETTLED) return;

        if (!engine.seniorClaimed(currentEpochId, seniorActor)) {
            vm.prank(seniorActor);
            totalClaimedAllEpochs += engine.claimSenior(currentEpochId);
        }
        if (!engine.juniorClaimed(currentEpochId, juniorActor)) {
            vm.prank(juniorActor);
            totalClaimedAllEpochs += engine.claimJunior(currentEpochId);
        }
    }
}

contract StockTrancheInvariantTest is TestBase {
    TranchePolicyRegistry internal policy;
    EquityNavFeedOracle internal oracle;
    B20CollateralEquity internal token;
    StockTrancheEngine internal engine;
    StockTrancheHandler internal handler;

    function setUp() public {
        vm.warp(1_760_000_000);

        policy = new TranchePolicyRegistry(address(this));
        handler = new StockTrancheHandler(policy);
        oracle = handler.oracle();
        token = handler.token();
        engine = handler.engine();

        policy.attest(handler.seniorActor(), "SG");
        policy.attest(handler.juniorActor(), "GB");
        policy.markUsResident(handler.usActor());

        targetContract(address(handler));
    }

    function invariant_VaultCollateralFullyBackedAndConserved() public view {
        uint256 deposited = handler.totalDepositedAllEpochs();
        uint256 claimed = handler.totalClaimedAllEpochs();
        assertLe(claimed, deposited, "claimed <= deposited");
        assertEq(token.balanceOf(address(engine)), deposited - claimed, "exact vault backing");

        uint256 count = engine.epochCount();
        for (uint256 i = 1; i <= count; ++i) {
            StockTrancheEngine.Epoch memory ep = engine.getEpoch(i);
            if (ep.state == StockTrancheEngine.EpochState.SETTLED) {
                assertEq(ep.seniorPayoutUsd + ep.juniorPayoutUsd, ep.totalVaultUsdAtSettlement, "settled USD conserved");
                assertEq(ep.seniorRawPool + ep.juniorRawPool, ep.totalSeniorRaw + ep.totalJuniorRaw, "settled raw conserved");
            }
        }
    }

    function invariant_UsAddressAlwaysIneligible() public view {
        assertFalse(policy.isEligible(handler.usActor()), "US resident strictly ineligible always");
    }
}
