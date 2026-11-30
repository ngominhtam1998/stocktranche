// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

interface Vm {
    function warp(uint256 newTimestamp) external;
    function prank(address msgSender) external;
    function startPrank(address msgSender) external;
    function stopPrank() external;
    function expectRevert(bytes4 revertData) external;
    function expectRevert(bytes calldata revertData) external;
    function assume(bool condition) external pure;
}

abstract contract TestBase {
    Vm internal constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    address[] private _targetedContracts;

    function targetContract(address newTargetContract) internal {
        _targetedContracts.push(newTargetContract);
    }

    function targetContracts() public view returns (address[] memory) {
        return _targetedContracts;
    }

    function bound(uint256 x, uint256 min, uint256 max) internal pure returns (uint256) {
        require(min <= max, "BOUND_RANGE");
        if (min == max) return min;
        return min + (x % (max - min + 1));
    }

    function assertTrue(bool cond, string memory msg_) internal pure {
        require(cond, msg_);
    }

    function assertFalse(bool cond, string memory msg_) internal pure {
        require(!cond, msg_);
    }

    function assertEq(uint256 a, uint256 b, string memory msg_) internal pure {
        require(a == b, msg_);
    }

    function assertEq(int256 a, int256 b, string memory msg_) internal pure {
        require(a == b, msg_);
    }

    function assertEq(address a, address b, string memory msg_) internal pure {
        require(a == b, msg_);
    }

    function assertEq(bytes2 a, bytes2 b, string memory msg_) internal pure {
        require(a == b, msg_);
    }

    function assertLe(uint256 a, uint256 b, string memory msg_) internal pure {
        require(a <= b, msg_);
    }

    function assertGe(uint256 a, uint256 b, string memory msg_) internal pure {
        require(a >= b, msg_);
    }

    function assertGt(uint256 a, uint256 b, string memory msg_) internal pure {
        require(a > b, msg_);
    }
}
