// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title TranchePolicyRegistry
/// @notice On-chain non-US eligibility attestation registry for StockTranche B20 structured equity products.
/// @dev Enforces permanent US restriction (ISO-3166-1 alpha-2 "US") across deposits, transfers, and redemptions.
contract TranchePolicyRegistry {
    bytes2 public constant BLOCKED_US = "US";

    address public owner;
    mapping(address => bool) public isAttested;
    mapping(address => bytes2) public jurisdictionOf;
    mapping(bytes2 => bool) public blockedJurisdiction;

    error Unauthorized();
    error InvalidAddress();
    error InvalidJurisdiction();
    error UsJurisdictionBlocked();
    error CannotUnblockUS();
    error JurisdictionBlocked(bytes2 jurisdiction);
    error AccountNotEligible(address account);
    error LengthMismatch();

    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);
    event AccountAttested(address indexed account, bytes2 indexed jurisdiction);
    event AccountRevoked(address indexed account);
    event JurisdictionBlockUpdated(bytes2 indexed jurisdiction, bool blocked);

    modifier onlyOwner() {
        if (msg.sender != owner) revert Unauthorized();
        _;
    }

    constructor(address initialOwner) {
        if (initialOwner == address(0)) revert InvalidAddress();
        owner = initialOwner;
        blockedJurisdiction[BLOCKED_US] = true;
        emit OwnershipTransferred(address(0), initialOwner);
        emit JurisdictionBlockUpdated(BLOCKED_US, true);
    }

    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert InvalidAddress();
        emit OwnershipTransferred(owner, newOwner);
        owner = newOwner;
    }

    function setJurisdictionBlocked(bytes2 jurisdiction, bool blocked) external onlyOwner {
        if (jurisdiction == bytes2(0)) revert InvalidJurisdiction();
        if (jurisdiction == BLOCKED_US && !blocked) revert CannotUnblockUS();
        blockedJurisdiction[jurisdiction] = blocked;
        emit JurisdictionBlockUpdated(jurisdiction, blocked);
    }

    function attest(address account, bytes2 jurisdiction) public onlyOwner {
        if (account == address(0)) revert InvalidAddress();
        if (jurisdiction == bytes2(0)) revert InvalidJurisdiction();
        if (jurisdiction == BLOCKED_US) revert UsJurisdictionBlocked();
        if (blockedJurisdiction[jurisdiction]) revert JurisdictionBlocked(jurisdiction);

        isAttested[account] = true;
        jurisdictionOf[account] = jurisdiction;
        emit AccountAttested(account, jurisdiction);
    }

    function attestBatch(address[] calldata accounts, bytes2[] calldata jurisdictions) external onlyOwner {
        uint256 len = accounts.length;
        if (len != jurisdictions.length) revert LengthMismatch();
        for (uint256 i = 0; i < len; ++i) {
            attest(accounts[i], jurisdictions[i]);
        }
    }

    function revoke(address account) external onlyOwner {
        isAttested[account] = false;
        emit AccountRevoked(account);
    }

    /// @notice Explicitly flags an account as US-resident so future checks revert with UsJurisdictionBlocked.
    function markUsResident(address account) external onlyOwner {
        if (account == address(0)) revert InvalidAddress();
        isAttested[account] = false;
        jurisdictionOf[account] = BLOCKED_US;
        emit AccountRevoked(account);
    }

    function isEligible(address account) public view returns (bool) {
        if (!isAttested[account]) return false;
        bytes2 j = jurisdictionOf[account];
        if (j == bytes2(0) || j == BLOCKED_US || blockedJurisdiction[j]) return false;
        return true;
    }

    function requireEligible(address account) external view {
        bytes2 j = jurisdictionOf[account];
        if (j == BLOCKED_US) revert UsJurisdictionBlocked();
        if (!isAttested[account] || j == bytes2(0) || blockedJurisdiction[j]) {
            revert AccountNotEligible(account);
        }
    }
}
