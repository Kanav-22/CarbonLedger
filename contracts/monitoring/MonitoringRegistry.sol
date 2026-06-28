// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";
import {ProjectRegistry} from "../registry/ProjectRegistry.sol";
import {CarbonCredit1155} from "../token/CarbonCredit1155.sol";

/**
 * @title MonitoringRegistry
 * @notice Stage 6 — continuous monitoring & reversal handling. The relayer periodically re-runs
 *         the satellite model and posts fresh observations here. When loss crosses a threshold,
 *         the affected credits are frozen (the offset can no longer be transferred or retired).
 *
 * @dev This contract must hold MONITOR_ROLE so it can freeze credits on the token.
 */
contract MonitoringRegistry is RoleAware {
    int256 private constant SCALE = DiscrepancyTypes.SCALE;

    ProjectRegistry public immutable projectRegistry;
    CarbonCredit1155 public immutable credit;

    // Loss fraction (scaled) at/above which a reversal is auto-flagged. Default 20% = 2000.
    int256 public reversalThresholdBps = 2000;

    mapping(uint256 => DiscrepancyTypes.MonitoringRecord[]) private _records;

    error ProjectMissing(uint256 projectId);

    event MonitoringRecorded(
        uint256 indexed projectId,
        int256 observedCoverBps,
        int256 lossBps,
        bytes32 sceneHash,
        string cid
    );
    event ReversalFlagged(uint256 indexed projectId, uint16 vintage, uint256 tokenId, int256 lossBps);
    event ReversalThresholdSet(int256 bps);

    constructor(
        address roleManager_,
        address projectRegistry_,
        address credit_
    ) RoleAware(roleManager_) {
        if (projectRegistry_ == address(0) || credit_ == address(0)) revert ZeroAddress();
        projectRegistry = ProjectRegistry(projectRegistry_);
        credit = CarbonCredit1155(credit_);
    }

    function setReversalThreshold(int256 bps) external onlyRole(roleManager.REGULATOR_ROLE()) {
        reversalThresholdBps = bps;
        emit ReversalThresholdSet(bps);
    }

    /**
     * @notice Record a monitoring observation. Callable by the relayer (ORACLE) or a monitor.
     */
    function recordMonitoring(
        uint256 projectId,
        int256 observedCoverBps,
        int256 lossBps,
        bytes32 sceneHash,
        string calldata cid
    ) external {
        if (
            !_hasRole(roleManager.ORACLE_ROLE(), msg.sender) &&
            !_hasRole(roleManager.MONITOR_ROLE(), msg.sender)
        ) {
            revert NotAuthorized(roleManager.MONITOR_ROLE(), msg.sender);
        }
        if (!projectRegistry.exists(projectId)) revert ProjectMissing(projectId);

        _records[projectId].push(
            DiscrepancyTypes.MonitoringRecord({
                observedCoverBps: observedCoverBps,
                lossBps: lossBps,
                sceneHash: sceneHash,
                cid: cid,
                timestamp: uint64(block.timestamp)
            })
        );

        emit MonitoringRecorded(projectId, observedCoverBps, lossBps, sceneHash, cid);
    }

    /**
     * @notice Flag a reversal for a specific vintage and freeze its credits. Auto-eligible when
     *         the supplied lossBps exceeds the threshold; a monitor/regulator may also force it.
     */
    function flagReversal(
        uint256 projectId,
        uint16 vintage,
        int256 lossBps,
        string calldata reason
    ) external {
        bool isMonitor = _hasRole(roleManager.MONITOR_ROLE(), msg.sender) ||
            _hasRole(roleManager.ORACLE_ROLE(), msg.sender) ||
            _hasRole(roleManager.REGULATOR_ROLE(), msg.sender);
        if (!isMonitor) revert NotAuthorized(roleManager.MONITOR_ROLE(), msg.sender);
        if (!projectRegistry.exists(projectId)) revert ProjectMissing(projectId);

        uint256 tokenId = credit.tokenIdFor(projectId, vintage);
        credit.setFrozen(tokenId, true, reason);
        projectRegistry.setStatus(projectId, DiscrepancyTypes.ProjectStatus.Flagged);

        emit ReversalFlagged(projectId, vintage, tokenId, lossBps);
    }

    function clearReversal(
        uint256 projectId,
        uint16 vintage,
        string calldata reason
    ) external onlyRole(roleManager.REGULATOR_ROLE()) {
        uint256 tokenId = credit.tokenIdFor(projectId, vintage);
        credit.setFrozen(tokenId, false, reason);
    }

    function getRecords(
        uint256 projectId
    ) external view returns (DiscrepancyTypes.MonitoringRecord[] memory) {
        return _records[projectId];
    }
}
