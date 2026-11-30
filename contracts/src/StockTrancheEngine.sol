// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {FullMath} from "./FullMath.sol";
import {TranchePolicyRegistry} from "./TranchePolicyRegistry.sol";
import {B20CollateralEquity} from "./B20CollateralEquity.sol";
import {EquityNavFeedOracle} from "./EquityNavFeedOracle.sol";

/// @title StockTrancheEngine
/// @notice B20-native Programmable Structured-Equity Vault supporting:
///         1) WaterfallTranche (Senior protected fixed-coupon stSNR + Junior leveraged first-loss stJNR)
///         2) BufferedCollarNote (Senior buffered equity note with downside shield & upside cap + Junior call-wing underwriter)
/// @dev Prices every tranche strictly on B20 multiplier-normalized economic value
///      (`economicPrice = nav * b20Multiplier / 1e18`) so stock splits (2:1, 8:1) and reinvested dividends
///      produce exact 0 wei return distortion and never trigger false junior liquidations or knock-ins.
contract StockTrancheEngine {
    uint256 public constant WAD = 1e18;
    uint256 public constant UNIT = 1e8;
    uint256 public constant BPS = 10_000;

    enum PayoffMode {
        WATERFALL_TRANCHE,
        BUFFERED_COLLAR
    }

    enum EpochState {
        NONE,
        OPEN,
        ACTIVE,
        SETTLED
    }

    struct EpochConfig {
        address collateral;
        PayoffMode mode;
        uint64 subscriptionDeadline;
        uint64 maturityTime;
        uint16 seniorCouponBps;
        uint16 bufferBps;
        uint16 upsideCapBps;
        string seriesLabel;
    }

    struct Epoch {
        address collateral;
        PayoffMode mode;
        EpochState state;
        uint64 subscriptionDeadline;
        uint64 maturityTime;
        uint16 seniorCouponBps;
        uint16 bufferBps;
        uint16 upsideCapBps;
        string seriesLabel;
        uint256 totalSeniorRaw;
        uint256 totalJuniorRaw;
        uint256 startNav;
        uint256 startMultiplier;
        uint256 startEconomicPrice;
        uint256 seniorPrincipalUsd;
        uint256 juniorPrincipalUsd;
        uint256 endNav;
        uint256 endMultiplier;
        uint256 endEconomicPrice;
        uint256 totalVaultUsdAtSettlement;
        uint256 seniorPayoutUsd;
        uint256 juniorPayoutUsd;
        uint256 seniorRawPool;
        uint256 juniorRawPool;
    }

    struct PayoffResult {
        uint256 totalVaultUsd;
        uint256 seniorPayoutUsd;
        uint256 juniorPayoutUsd;
        uint256 seniorRawPool;
        uint256 juniorRawPool;
    }

    address public owner;
    TranchePolicyRegistry public immutable policyRegistry;
    EquityNavFeedOracle public immutable oracle;
    uint256 public epochCount;

    mapping(uint256 => Epoch) private _epochs;
    mapping(uint256 => mapping(address => uint256)) public seniorDeposits;
    mapping(uint256 => mapping(address => uint256)) public juniorDeposits;
    mapping(uint256 => mapping(address => bool)) public seniorClaimed;
    mapping(uint256 => mapping(address => bool)) public juniorClaimed;

    error Unauthorized();
    error InvalidAddress();
    error InvalidConfig();
    error InvalidAmount();
    error InvalidEpochState(EpochState expected, EpochState actual);
    error SubscriptionClosed();
    error SubscriptionStillOpen();
    error InsufficientTrancheLiquidity();
    error EpochNotMatured(uint256 currentTime, uint256 maturityTime);
    error NothingToClaim();
    error AlreadyClaimed();
    error ZeroEconomicPrice();

    event EpochCreated(
        uint256 indexed epochId,
        address indexed collateral,
        PayoffMode mode,
        uint64 subscriptionDeadline,
        uint64 maturityTime,
        uint16 seniorCouponBps,
        uint16 bufferBps,
        uint16 upsideCapBps,
        string seriesLabel
    );
    event SeniorDeposited(uint256 indexed epochId, address indexed account, uint256 rawAmount);
    event JuniorDeposited(uint256 indexed epochId, address indexed account, uint256 rawAmount);
    event EpochLocked(
        uint256 indexed epochId,
        uint256 startNav,
        uint256 startMultiplier,
        uint256 startEconomicPrice,
        uint256 seniorPrincipalUsd,
        uint256 juniorPrincipalUsd
    );
    event EpochSettled(
        uint256 indexed epochId,
        uint256 endNav,
        uint256 endMultiplier,
        uint256 endEconomicPrice,
        uint256 seniorPayoutUsd,
        uint256 juniorPayoutUsd,
        uint256 seniorRawPool,
        uint256 juniorRawPool
    );
    event SeniorClaimed(uint256 indexed epochId, address indexed account, uint256 rawPayout);
    event JuniorClaimed(uint256 indexed epochId, address indexed account, uint256 rawPayout);

    modifier onlyOwner() {
        if (msg.sender != owner) revert Unauthorized();
        _;
    }

    constructor(address policyRegistry_, address oracle_, address initialOwner_) {
        if (policyRegistry_ == address(0) || oracle_ == address(0) || initialOwner_ == address(0)) {
            revert InvalidAddress();
        }
        policyRegistry = TranchePolicyRegistry(policyRegistry_);
        oracle = EquityNavFeedOracle(oracle_);
        owner = initialOwner_;
    }

    function getEpoch(uint256 epochId) external view returns (Epoch memory) {
        return _epochs[epochId];
    }

    function createEpoch(EpochConfig calldata cfg) external onlyOwner returns (uint256 epochId) {
        if (cfg.collateral == address(0)) revert InvalidAddress();
        if (cfg.subscriptionDeadline <= block.timestamp || cfg.maturityTime <= cfg.subscriptionDeadline) {
            revert InvalidConfig();
        }
        if (cfg.seniorCouponBps > 5_000 || cfg.bufferBps > 5_000 || cfg.upsideCapBps > 10_000) {
            revert InvalidConfig();
        }

        epochId = ++epochCount;
        Epoch storage ep = _epochs[epochId];
        ep.collateral = cfg.collateral;
        ep.mode = cfg.mode;
        ep.state = EpochState.OPEN;
        ep.subscriptionDeadline = cfg.subscriptionDeadline;
        ep.maturityTime = cfg.maturityTime;
        ep.seniorCouponBps = cfg.seniorCouponBps;
        ep.bufferBps = cfg.bufferBps;
        ep.upsideCapBps = cfg.upsideCapBps;
        ep.seriesLabel = cfg.seriesLabel;

        emit EpochCreated(
            epochId,
            cfg.collateral,
            cfg.mode,
            cfg.subscriptionDeadline,
            cfg.maturityTime,
            cfg.seniorCouponBps,
            cfg.bufferBps,
            cfg.upsideCapBps,
            cfg.seriesLabel
        );
    }

    function depositSenior(uint256 epochId, uint256 rawAmount) external {
        policyRegistry.requireEligible(msg.sender);
        if (rawAmount == 0) revert InvalidAmount();

        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.OPEN) revert InvalidEpochState(EpochState.OPEN, ep.state);
        if (block.timestamp > ep.subscriptionDeadline) revert SubscriptionClosed();

        seniorDeposits[epochId][msg.sender] += rawAmount;
        ep.totalSeniorRaw += rawAmount;

        B20CollateralEquity(ep.collateral).transferFrom(msg.sender, address(this), rawAmount);
        emit SeniorDeposited(epochId, msg.sender, rawAmount);
    }

    function depositJunior(uint256 epochId, uint256 rawAmount) external {
        policyRegistry.requireEligible(msg.sender);
        if (rawAmount == 0) revert InvalidAmount();

        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.OPEN) revert InvalidEpochState(EpochState.OPEN, ep.state);
        if (block.timestamp > ep.subscriptionDeadline) revert SubscriptionClosed();

        juniorDeposits[epochId][msg.sender] += rawAmount;
        ep.totalJuniorRaw += rawAmount;

        B20CollateralEquity(ep.collateral).transferFrom(msg.sender, address(this), rawAmount);
        emit JuniorDeposited(epochId, msg.sender, rawAmount);
    }

    /// @notice Locks initial Chainlink NAV and B20 corporate-action multiplier snapshot for the epoch.
    /// @dev Callable by owner at any time during OPEN once both tranches are funded, or permissionlessly after deadline.
    function lockEpoch(uint256 epochId) external {
        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.OPEN) revert InvalidEpochState(EpochState.OPEN, ep.state);
        if (msg.sender != owner && block.timestamp < ep.subscriptionDeadline) {
            revert SubscriptionStillOpen();
        }
        if (ep.totalSeniorRaw == 0 || ep.totalJuniorRaw == 0) revert InsufficientTrancheLiquidity();

        uint256 nav = oracle.lockStartNav(epochId, ep.collateral);
        uint256 mult = B20CollateralEquity(ep.collateral).multiplier();
        uint256 econPrice = FullMath.mulDiv(nav, mult, WAD);
        if (econPrice == 0) revert ZeroEconomicPrice();

        ep.startNav = nav;
        ep.startMultiplier = mult;
        ep.startEconomicPrice = econPrice;
        ep.seniorPrincipalUsd = FullMath.mulDiv(ep.totalSeniorRaw, econPrice, UNIT);
        ep.juniorPrincipalUsd = FullMath.mulDiv(ep.totalJuniorRaw, econPrice, UNIT);
        ep.state = EpochState.ACTIVE;

        emit EpochLocked(epochId, nav, mult, econPrice, ep.seniorPrincipalUsd, ep.juniorPrincipalUsd);
    }

    /// @notice Settles a matured epoch using multiplier-normalized economic prices (`endNav * endMultiplier / 1e18`).
    function settleEpoch(uint256 epochId) external {
        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.ACTIVE) revert InvalidEpochState(EpochState.ACTIVE, ep.state);
        if (block.timestamp < ep.maturityTime) {
            revert EpochNotMatured(block.timestamp, ep.maturityTime);
        }

        uint256 nav = oracle.lockEndNav(epochId, ep.collateral);
        uint256 mult = B20CollateralEquity(ep.collateral).multiplier();
        uint256 econPrice = FullMath.mulDiv(nav, mult, WAD);
        if (econPrice == 0) revert ZeroEconomicPrice();

        PayoffResult memory r = computePayoff(
            ep.mode,
            ep.totalSeniorRaw,
            ep.totalJuniorRaw,
            ep.startEconomicPrice,
            econPrice,
            ep.seniorCouponBps,
            ep.bufferBps,
            ep.upsideCapBps
        );

        ep.endNav = nav;
        ep.endMultiplier = mult;
        ep.endEconomicPrice = econPrice;
        ep.totalVaultUsdAtSettlement = r.totalVaultUsd;
        ep.seniorPayoutUsd = r.seniorPayoutUsd;
        ep.juniorPayoutUsd = r.juniorPayoutUsd;
        ep.seniorRawPool = r.seniorRawPool;
        ep.juniorRawPool = r.juniorRawPool;
        ep.state = EpochState.SETTLED;

        emit EpochSettled(
            epochId,
            nav,
            mult,
            econPrice,
            r.seniorPayoutUsd,
            r.juniorPayoutUsd,
            r.seniorRawPool,
            r.juniorRawPool
        );
    }

    function claimSenior(uint256 epochId) external returns (uint256 payoutRaw) {
        policyRegistry.requireEligible(msg.sender);
        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.SETTLED) revert InvalidEpochState(EpochState.SETTLED, ep.state);
        if (seniorClaimed[epochId][msg.sender]) revert AlreadyClaimed();

        uint256 userDep = seniorDeposits[epochId][msg.sender];
        if (userDep == 0) revert NothingToClaim();

        seniorClaimed[epochId][msg.sender] = true;
        payoutRaw = FullMath.mulDiv(ep.seniorRawPool, userDep, ep.totalSeniorRaw);

        if (payoutRaw > 0) {
            B20CollateralEquity(ep.collateral).transfer(msg.sender, payoutRaw);
        }
        emit SeniorClaimed(epochId, msg.sender, payoutRaw);
    }

    function claimJunior(uint256 epochId) external returns (uint256 payoutRaw) {
        policyRegistry.requireEligible(msg.sender);
        Epoch storage ep = _epochs[epochId];
        if (ep.state != EpochState.SETTLED) revert InvalidEpochState(EpochState.SETTLED, ep.state);
        if (juniorClaimed[epochId][msg.sender]) revert AlreadyClaimed();

        uint256 userDep = juniorDeposits[epochId][msg.sender];
        if (userDep == 0) revert NothingToClaim();

        juniorClaimed[epochId][msg.sender] = true;
        payoutRaw = FullMath.mulDiv(ep.juniorRawPool, userDep, ep.totalJuniorRaw);

        if (payoutRaw > 0) {
            B20CollateralEquity(ep.collateral).transfer(msg.sender, payoutRaw);
        }
        emit JuniorClaimed(epochId, msg.sender, payoutRaw);
    }

    /// @notice Pure structured-product payoff waterfall with exact conservation:
    ///         `seniorPayoutUsd + juniorPayoutUsd == totalVaultUsd` and
    ///         `seniorRawPool + juniorRawPool == totalSeniorRaw + totalJuniorRaw`.
    function computePayoff(
        PayoffMode mode,
        uint256 totalSeniorRaw,
        uint256 totalJuniorRaw,
        uint256 startEconPrice,
        uint256 endEconPrice,
        uint16 seniorCouponBps,
        uint16 bufferBps,
        uint16 upsideCapBps
    ) public pure returns (PayoffResult memory r) {
        if (startEconPrice == 0 || endEconPrice == 0) revert ZeroEconomicPrice();

        uint256 totalRaw = totalSeniorRaw + totalJuniorRaw;
        uint256 seniorPrincipalUsd = FullMath.mulDiv(totalSeniorRaw, startEconPrice, UNIT);
        r.totalVaultUsd = FullMath.mulDiv(totalRaw, endEconPrice, UNIT);

        uint256 seniorTargetUsd;
        if (mode == PayoffMode.WATERFALL_TRANCHE) {
            seniorTargetUsd = FullMath.mulDiv(seniorPrincipalUsd, BPS + seniorCouponBps, BPS);
        } else {
            if (endEconPrice >= startEconPrice) {
                uint256 uncappedUsd = FullMath.mulDiv(seniorPrincipalUsd, endEconPrice, startEconPrice);
                uint256 cappedUsd = FullMath.mulDiv(seniorPrincipalUsd, BPS + upsideCapBps, BPS);
                seniorTargetUsd = uncappedUsd < cappedUsd ? uncappedUsd : cappedUsd;
            } else {
                uint256 floorPrice = FullMath.mulDiv(startEconPrice, BPS - bufferBps, BPS);
                if (endEconPrice >= floorPrice) {
                    seniorTargetUsd = seniorPrincipalUsd;
                } else {
                    uint256 bufferedPrice = endEconPrice + FullMath.mulDiv(startEconPrice, bufferBps, BPS);
                    seniorTargetUsd = FullMath.mulDiv(seniorPrincipalUsd, bufferedPrice, startEconPrice);
                }
            }
        }

        r.seniorPayoutUsd = seniorTargetUsd < r.totalVaultUsd ? seniorTargetUsd : r.totalVaultUsd;
        r.juniorPayoutUsd = r.totalVaultUsd - r.seniorPayoutUsd;

        if (r.totalVaultUsd == 0) {
            r.seniorRawPool = 0;
            r.juniorRawPool = totalRaw;
        } else {
            r.seniorRawPool = FullMath.mulDiv(totalRaw, r.seniorPayoutUsd, r.totalVaultUsd);
            if (r.seniorRawPool > totalRaw) r.seniorRawPool = totalRaw;
            r.juniorRawPool = totalRaw - r.seniorRawPool;
        }
    }

    /// @notice On-chain simulator previewing multiplier-normalized settlement at arbitrary `(simNav8, simMult18)`.
    function previewPayoff(uint256 epochId, uint256 simNav8, uint256 simMult18)
        external
        view
        returns (PayoffResult memory)
    {
        Epoch storage ep = _epochs[epochId];
        uint256 simEconPrice = FullMath.mulDiv(simNav8, simMult18, WAD);
        return computePayoff(
            ep.mode,
            ep.totalSeniorRaw,
            ep.totalJuniorRaw,
            ep.startEconomicPrice,
            simEconPrice,
            ep.seniorCouponBps,
            ep.bufferBps,
            ep.upsideCapBps
        );
    }

    /// @notice Compares a naive raw-NAV DeFi vault (ignoring B20 multiplier) vs StockTranche B20-normalized pricing.
    function compareNaiveVsNormalized(uint256 epochId, uint256 simNav8, uint256 simMult18)
        external
        view
        returns (
            uint256 naiveSeniorUsd,
            uint256 naiveJuniorUsd,
            uint256 normalizedSeniorUsd,
            uint256 normalizedJuniorUsd
        )
    {
        Epoch storage ep = _epochs[epochId];
        PayoffResult memory naiveRes = computePayoff(
            ep.mode,
            ep.totalSeniorRaw,
            ep.totalJuniorRaw,
            ep.startNav,
            simNav8,
            ep.seniorCouponBps,
            ep.bufferBps,
            ep.upsideCapBps
        );
        uint256 simEconPrice = FullMath.mulDiv(simNav8, simMult18, WAD);
        PayoffResult memory normRes = computePayoff(
            ep.mode,
            ep.totalSeniorRaw,
            ep.totalJuniorRaw,
            ep.startEconomicPrice,
            simEconPrice,
            ep.seniorCouponBps,
            ep.bufferBps,
            ep.upsideCapBps
        );
        return (
            naiveRes.seniorPayoutUsd,
            naiveRes.juniorPayoutUsd,
            normRes.seniorPayoutUsd,
            normRes.juniorPayoutUsd
        );
    }
}
