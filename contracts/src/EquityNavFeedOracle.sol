// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title EquityNavFeedOracle
/// @notice Chainlink AggregatorV3-compatible NAV feed oracle with staleness guards and immutable epoch NAV snapshots.
contract EquityNavFeedOracle {
    struct FeedState {
        int256 answer;
        uint80 roundId;
        uint256 updatedAt;
        uint8 decimals;
        uint256 maxStaleness;
        address mainnetMirrorFeed;
        bool configured;
    }

    address public owner;
    mapping(address => bool) public authorizedEngines;
    mapping(address => FeedState) public feeds;
    mapping(uint256 => uint256) public epochStartNav;
    mapping(uint256 => uint256) public epochEndNav;

    error Unauthorized();
    error InvalidAddress();
    error InvalidPrice();
    error InvalidStaleness();
    error FeedNotConfigured(address asset);
    error StaleNavFeed(address asset, uint256 updatedAt, uint256 maxStaleness);
    error SnapshotAlreadyLocked(uint256 epochId);

    event FeedConfigured(address indexed asset, uint8 decimals, uint256 maxStaleness, address mainnetMirrorFeed);
    event EngineAuthorized(address indexed engine, bool authorized);
    event NavUpdated(address indexed asset, uint80 indexed roundId, int256 price, uint256 updatedAt);
    event EpochStartNavLocked(uint256 indexed epochId, address indexed asset, uint256 nav);
    event EpochEndNavLocked(uint256 indexed epochId, address indexed asset, uint256 nav);

    modifier onlyOwner() {
        if (msg.sender != owner) revert Unauthorized();
        _;
    }

    modifier onlyEngine() {
        if (!authorizedEngines[msg.sender]) revert Unauthorized();
        _;
    }

    constructor(address initialOwner) {
        if (initialOwner == address(0)) revert InvalidAddress();
        owner = initialOwner;
    }

    function setEngine(address engine, bool authorized) external onlyOwner {
        if (engine == address(0)) revert InvalidAddress();
        authorizedEngines[engine] = authorized;
        emit EngineAuthorized(engine, authorized);
    }

    function configureFeed(
        address asset,
        uint8 feedDecimals,
        uint256 maxStaleness,
        address mainnetMirrorFeed
    ) external onlyOwner {
        if (asset == address(0)) revert InvalidAddress();
        if (maxStaleness == 0) revert InvalidStaleness();

        FeedState storage f = feeds[asset];
        f.decimals = feedDecimals;
        f.maxStaleness = maxStaleness;
        f.mainnetMirrorFeed = mainnetMirrorFeed;
        f.configured = true;

        emit FeedConfigured(asset, feedDecimals, maxStaleness, mainnetMirrorFeed);
    }

    function updateNav(address asset, int256 price) external onlyOwner {
        FeedState storage f = feeds[asset];
        if (!f.configured) revert FeedNotConfigured(asset);
        if (price <= 0) revert InvalidPrice();

        f.roundId += 1;
        f.answer = price;
        f.updatedAt = block.timestamp;

        emit NavUpdated(asset, f.roundId, price, block.timestamp);
    }

    /// @notice Chainlink AggregatorV3Interface-compatible tuple view for a specific B20 asset.
    function latestRoundData(address asset)
        external
        view
        returns (
            uint80 roundId,
            int256 answer,
            uint256 startedAt,
            uint256 updatedAt,
            uint80 answeredInRound
        )
    {
        FeedState storage f = feeds[asset];
        if (!f.configured) revert FeedNotConfigured(asset);
        return (f.roundId, f.answer, f.updatedAt, f.updatedAt, f.roundId);
    }

    function getFreshNav(address asset) public view returns (uint256 nav, uint256 updatedAt, uint80 roundId) {
        FeedState storage f = feeds[asset];
        if (!f.configured) revert FeedNotConfigured(asset);
        if (f.answer <= 0) revert InvalidPrice();
        if (block.timestamp > f.updatedAt + f.maxStaleness) {
            revert StaleNavFeed(asset, f.updatedAt, f.maxStaleness);
        }
        return (uint256(f.answer), f.updatedAt, f.roundId);
    }

    function lockStartNav(uint256 epochId, address asset) external onlyEngine returns (uint256 nav) {
        if (epochStartNav[epochId] != 0) revert SnapshotAlreadyLocked(epochId);
        (nav,,) = getFreshNav(asset);
        epochStartNav[epochId] = nav;
        emit EpochStartNavLocked(epochId, asset, nav);
    }

    function lockEndNav(uint256 epochId, address asset) external onlyEngine returns (uint256 nav) {
        if (epochEndNav[epochId] != 0) revert SnapshotAlreadyLocked(epochId);
        (nav,,) = getFreshNav(asset);
        epochEndNav[epochId] = nav;
        emit EpochEndNavLocked(epochId, asset, nav);
    }
}
