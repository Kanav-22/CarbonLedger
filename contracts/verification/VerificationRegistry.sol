// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";

/**
 * @title VerificationRegistry
 * @notice Immutable on-chain store of the interpretable, field-by-field discrepancy report
 *         (claimed vs observed). This is the anchored novelty: a regulator can read the
 *         per-field numbers directly, and every verdict is bound to the model + evidence that
 *         produced it. Only the VerificationOracle may record results.
 */
contract VerificationRegistry is RoleAware {
    // The single contract permitted to record results (the trust-bridge sink).
    address public oracle;

    mapping(uint256 => DiscrepancyTypes.DiscrepancyReport) private _latest;
    mapping(uint256 => DiscrepancyTypes.DiscrepancyReport[]) private _history;

    error OnlyOracle(address caller);
    error OracleAlreadySet();
    error NoVerification(uint256 projectId);

    event OracleSet(address indexed oracle);
    event VerificationRecorded(
        uint256 indexed projectId,
        DiscrepancyTypes.Grade grade,
        bytes32 reportHash,
        bytes32 modelWeightsHash,
        uint256 historyIndex
    );

    constructor(address roleManager_) RoleAware(roleManager_) {}

    /// @notice One-time wiring of the oracle. Regulator-governed.
    function setOracle(address oracle_) external onlyRole(roleManager.REGULATOR_ROLE()) {
        if (oracle != address(0)) revert OracleAlreadySet();
        if (oracle_ == address(0)) revert ZeroAddress();
        oracle = oracle_;
        emit OracleSet(oracle_);
    }

    /// @notice Record a verification result. Only the oracle.
    function recordVerification(
        uint256 projectId,
        DiscrepancyTypes.DiscrepancyReport calldata report
    ) external returns (uint256 historyIndex) {
        if (msg.sender != oracle) revert OnlyOracle(msg.sender);

        _latest[projectId] = report;
        historyIndex = _history[projectId].length;
        _history[projectId].push(report);

        emit VerificationRecorded(
            projectId,
            report.grade,
            report.reportHash,
            report.modelWeightsHash,
            historyIndex
        );
    }

    function getLatest(
        uint256 projectId
    ) external view returns (DiscrepancyTypes.DiscrepancyReport memory) {
        DiscrepancyTypes.DiscrepancyReport memory r = _latest[projectId];
        if (r.timestamp == 0) revert NoVerification(projectId);
        return r;
    }

    function hasVerification(uint256 projectId) external view returns (bool) {
        return _latest[projectId].timestamp != 0;
    }

    function getHistory(
        uint256 projectId
    ) external view returns (DiscrepancyTypes.DiscrepancyReport[] memory) {
        return _history[projectId];
    }

    function latestGrade(uint256 projectId) external view returns (DiscrepancyTypes.Grade) {
        return _latest[projectId].grade;
    }
}
