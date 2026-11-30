// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {FullMath} from "./FullMath.sol";
import {TranchePolicyRegistry} from "./TranchePolicyRegistry.sol";

/// @title B20CollateralEquity
/// @notice Base B20-compatible tokenized equity collateral token (8 decimals, 1e18 corporate-action multiplier)
///         with on-chain non-US PolicyRegistry transfer, mint, and burn gating.
contract B20CollateralEquity {
    uint8 public constant decimals = 8;
    uint256 public constant WAD = 1e18;
    uint256 public constant UNIT = 1e8;

    string public name;
    string public symbol;
    string public isin;
    address public immutable mainnetB20Mirror;
    TranchePolicyRegistry public immutable policyRegistry;

    address public owner;
    uint256 public multiplier;
    uint256 public totalSupply;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => bool) public protocolExempt;

    error Unauthorized();
    error InvalidAddress();
    error InvalidMultiplier();
    error InsufficientBalance();
    error InsufficientAllowance();

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event MultiplierUpdated(uint256 previousMultiplier, uint256 newMultiplier, string reason);
    event ProtocolExemptUpdated(address indexed account, bool exempt);

    modifier onlyOwner() {
        if (msg.sender != owner) revert Unauthorized();
        _;
    }

    constructor(
        string memory name_,
        string memory symbol_,
        string memory isin_,
        address mainnetB20Mirror_,
        address policyRegistry_,
        uint256 initialMultiplier_,
        address initialOwner_
    ) {
        if (policyRegistry_ == address(0) || initialOwner_ == address(0)) revert InvalidAddress();
        if (initialMultiplier_ == 0) revert InvalidMultiplier();

        name = name_;
        symbol = symbol_;
        isin = isin_;
        mainnetB20Mirror = mainnetB20Mirror_;
        policyRegistry = TranchePolicyRegistry(policyRegistry_);
        multiplier = initialMultiplier_;
        owner = initialOwner_;
    }

    function setProtocolExempt(address account, bool exempt) external onlyOwner {
        if (account == address(0)) revert InvalidAddress();
        protocolExempt[account] = exempt;
        emit ProtocolExemptUpdated(account, exempt);
    }

    /// @notice Applies a B20 corporate-action multiplier update (e.g., 2:1 split -> 2e18, 8:1 split -> 8e18, reinvested dividend -> 1.010571e18).
    function applyMultiplier(uint256 newMultiplier, string calldata reason) external onlyOwner {
        if (newMultiplier == 0) revert InvalidMultiplier();
        uint256 prev = multiplier;
        multiplier = newMultiplier;
        emit MultiplierUpdated(prev, newMultiplier, reason);
    }

    /// @notice Multiplier-adjusted effective share units (8 decimals).
    function effectiveBalanceOf(address account) external view returns (uint256) {
        return FullMath.mulDiv(balanceOf[account], multiplier, WAD);
    }

    /// @notice Multiplier-normalized economic price per 1 raw B20 token (8 decimals USD).
    function economicPrice(uint256 nav8) public view returns (uint256) {
        return FullMath.mulDiv(nav8, multiplier, WAD);
    }

    /// @notice Multiplier-normalized USD economic value of `rawUnits` B20 tokens at `nav8` (8 decimals USD).
    function effectiveValue(uint256 rawUnits, uint256 nav8) external view returns (uint256) {
        return FullMath.mulDiv(rawUnits, economicPrice(nav8), UNIT);
    }

    function mint(address to, uint256 amount) external onlyOwner {
        if (to == address(0)) revert InvalidAddress();
        _requirePolicy(to);
        totalSupply += amount;
        balanceOf[to] += amount;
        emit Transfer(address(0), to, amount);
    }

    function burn(address from, uint256 amount) external onlyOwner {
        _requirePolicy(from);
        uint256 bal = balanceOf[from];
        if (bal < amount) revert InsufficientBalance();
        unchecked {
            balanceOf[from] = bal - amount;
            totalSupply -= amount;
        }
        emit Transfer(from, address(0), amount);
    }

    function approve(address spender, uint256 amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        emit Approval(msg.sender, spender, amount);
        return true;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        _transfer(msg.sender, to, amount);
        return true;
    }

    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (allowed != type(uint256).max) {
            if (allowed < amount) revert InsufficientAllowance();
            unchecked {
                allowance[from][msg.sender] = allowed - amount;
            }
        }
        _transfer(from, to, amount);
        return true;
    }

    function _transfer(address from, address to, uint256 amount) internal {
        if (to == address(0)) revert InvalidAddress();
        _requirePolicy(from);
        _requirePolicy(to);
        uint256 bal = balanceOf[from];
        if (bal < amount) revert InsufficientBalance();
        unchecked {
            balanceOf[from] = bal - amount;
            balanceOf[to] += amount;
        }
        emit Transfer(from, to, amount);
    }

    function _requirePolicy(address account) internal view {
        if (!protocolExempt[account]) {
            policyRegistry.requireEligible(account);
        }
    }
}
