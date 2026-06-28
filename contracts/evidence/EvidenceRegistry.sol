// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";
import {ProjectRegistry} from "../registry/ProjectRegistry.sol";

/**
 * @title EvidenceRegistry
 * @notice Content-addressed evidence store. Large files (PDD, GeoJSON, satellite manifests)
 *         live on IPFS; only their sha256 + CID + metadata are anchored here. These hashes
 *         are what the off-chain ML service later proves it consumed (the input-data binding
 *         used by the trust bridge).
 */
contract EvidenceRegistry is RoleAware {
    struct Evidence {
        DiscrepancyTypes.EvidenceType kind;
        bytes32 sha256Hash;
        string cid;
        uint64 timestamp;
        address submitter;
    }

    ProjectRegistry public immutable projects;

    mapping(uint256 => Evidence[]) private _evidence;

    error ProjectNotFound(uint256 projectId);
    error NotProjectDeveloper(uint256 projectId, address caller);
    error EmptyCid();

    event EvidenceAnchored(
        uint256 indexed projectId,
        uint256 indexed index,
        DiscrepancyTypes.EvidenceType kind,
        bytes32 sha256Hash,
        string cid,
        address submitter
    );

    constructor(address roleManager_, address projectRegistry_) RoleAware(roleManager_) {
        if (projectRegistry_ == address(0)) revert ZeroAddress();
        projects = ProjectRegistry(projectRegistry_);
    }

    /**
     * @notice Anchor a piece of evidence for a project. The project developer (or a monitor,
     *         for monitoring scenes) submits the hash + IPFS CID.
     */
    function addEvidence(
        uint256 projectId,
        DiscrepancyTypes.EvidenceType kind,
        bytes32 sha256Hash,
        string calldata cid
    ) external returns (uint256 index) {
        if (!projects.exists(projectId)) revert ProjectNotFound(projectId);
        if (bytes(cid).length == 0) revert EmptyCid();

        bool isDeveloper = projects.developerOf(projectId) == msg.sender;
        bool isMonitor = _hasRole(roleManager.MONITOR_ROLE(), msg.sender);
        if (!isDeveloper && !isMonitor) revert NotProjectDeveloper(projectId, msg.sender);

        index = _evidence[projectId].length;
        _evidence[projectId].push(
            Evidence({
                kind: kind,
                sha256Hash: sha256Hash,
                cid: cid,
                timestamp: uint64(block.timestamp),
                submitter: msg.sender
            })
        );

        emit EvidenceAnchored(projectId, index, kind, sha256Hash, cid, msg.sender);
    }

    function getEvidence(uint256 projectId) external view returns (Evidence[] memory) {
        return _evidence[projectId];
    }

    function evidenceCount(uint256 projectId) external view returns (uint256) {
        return _evidence[projectId].length;
    }

    /**
     * @notice Returns the sha256 of the most recent evidence of a given kind, or bytes32(0)
     *         if none. Used by the oracle to bind a verdict to anchored inputs.
     */
    function latestHashOf(
        uint256 projectId,
        DiscrepancyTypes.EvidenceType kind
    ) external view returns (bytes32) {
        Evidence[] storage list = _evidence[projectId];
        for (uint256 i = list.length; i > 0; i--) {
            if (list[i - 1].kind == kind) return list[i - 1].sha256Hash;
        }
        return bytes32(0);
    }
}
