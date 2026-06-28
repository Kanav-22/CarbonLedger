// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IRoleManager} from "./RoleManager.sol";

/**
 * @title RoleAware
 * @notice Base contract for components that delegate access control to the central RoleManager.
 */
abstract contract RoleAware {
    IRoleManager public immutable roleManager;

    error NotAuthorized(bytes32 role, address account);
    error ZeroAddress();

    constructor(address roleManager_) {
        if (roleManager_ == address(0)) revert ZeroAddress();
        roleManager = IRoleManager(roleManager_);
    }

    modifier onlyRole(bytes32 role) {
        if (!roleManager.hasRole(role, msg.sender)) revert NotAuthorized(role, msg.sender);
        _;
    }

    function _hasRole(bytes32 role, address account) internal view returns (bool) {
        return roleManager.hasRole(role, account);
    }
}
