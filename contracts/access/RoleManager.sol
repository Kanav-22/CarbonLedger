// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControlEnumerable} from "@openzeppelin/contracts/access/extensions/AccessControlEnumerable.sol";

/**
 * @title IRoleManager
 * @notice Minimal interface other Carbon Ledger contracts use to query roles from the
 *         single source of truth.
 */
interface IRoleManager {
    function hasRole(bytes32 role, address account) external view returns (bool);

    function PROJECT_DEVELOPER_ROLE() external view returns (bytes32);

    function AUDITOR_ROLE() external view returns (bytes32);

    function REGULATOR_ROLE() external view returns (bytes32);

    function ORACLE_ROLE() external view returns (bytes32);

    function MONITOR_ROLE() external view returns (bytes32);
}

/**
 * @title RoleManager
 * @notice Central access-control registry for the whole system. Every other contract reads
 *         roles from here so there is exactly one source of truth.
 *
 * Roles:
 *  - DEFAULT_ADMIN_ROLE : super admin (deployer). Admin of REGULATOR_ROLE.
 *  - REGULATOR_ROLE     : governs policy; onboards developers, auditors, oracles, monitors.
 *  - PROJECT_DEVELOPER_ROLE : may register projects and submit evidence.
 *  - AUDITOR_ROLE       : may co-sign borderline issuance decisions.
 *  - ORACLE_ROLE        : the trust-bridge relayer; may record verification/monitoring results.
 *  - MONITOR_ROLE       : may record monitoring observations / flag reversals.
 *
 * Buyers are intentionally permissionless (anyone can hold/transfer/retire credits).
 */
contract RoleManager is AccessControlEnumerable {
    bytes32 public constant REGULATOR_ROLE = keccak256("REGULATOR_ROLE");
    bytes32 public constant PROJECT_DEVELOPER_ROLE = keccak256("PROJECT_DEVELOPER_ROLE");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR_ROLE");
    bytes32 public constant ORACLE_ROLE = keccak256("ORACLE_ROLE");
    bytes32 public constant MONITOR_ROLE = keccak256("MONITOR_ROLE");

    /**
     * @param admin address granted DEFAULT_ADMIN_ROLE and REGULATOR_ROLE at deploy.
     */
    constructor(address admin) {
        require(admin != address(0), "RoleManager: zero admin");
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(REGULATOR_ROLE, admin);

        // The regulator is the operational admin for the day-to-day roles.
        _setRoleAdmin(PROJECT_DEVELOPER_ROLE, REGULATOR_ROLE);
        _setRoleAdmin(AUDITOR_ROLE, REGULATOR_ROLE);
        _setRoleAdmin(ORACLE_ROLE, REGULATOR_ROLE);
        _setRoleAdmin(MONITOR_ROLE, REGULATOR_ROLE);
    }
}
