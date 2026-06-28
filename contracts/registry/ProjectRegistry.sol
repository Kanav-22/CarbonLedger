// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware, IRoleManager} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";

/**
 * @title ProjectRegistry
 * @notice Canonical on-chain identity for each carbon project — the "claim" record.
 *         Project developers register here; the registry tracks lifecycle status, which
 *         downstream contracts (gate, monitoring) update via authorized roles.
 */
contract ProjectRegistry is RoleAware {
    using DiscrepancyTypes for DiscrepancyTypes.ProjectStatus;

    struct Project {
        address developer;
        string registryRef; // external registry id, e.g. "VCS-844"
        bytes32 pddHash; // sha256 of the Project Design Document
        bytes32 polygonHash; // sha256 of the GeoJSON boundary
        DiscrepancyTypes.ProjectStatus status;
        uint64 createdAt;
    }

    uint256 public nextProjectId = 1;
    mapping(uint256 => Project) private _projects;

    // Addresses authorized to advance project status (set to gate / monitoring / verification contracts).
    mapping(address => bool) public statusWriters;

    error ProjectNotFound(uint256 projectId);
    error EmptyRegistryRef();
    error NotStatusWriter(address caller);

    event ProjectRegistered(
        uint256 indexed projectId,
        address indexed developer,
        string registryRef,
        bytes32 pddHash,
        bytes32 polygonHash
    );
    event ProjectStatusChanged(uint256 indexed projectId, DiscrepancyTypes.ProjectStatus status);
    event StatusWriterSet(address indexed writer, bool allowed);

    constructor(address roleManager_) RoleAware(roleManager_) {}

    /**
     * @notice Authorize a contract (gate / verification / monitoring) to advance project status.
     * @dev Regulator-governed wiring step.
     */
    function setStatusWriter(address writer, bool allowed) external onlyRole(roleManager.REGULATOR_ROLE()) {
        if (writer == address(0)) revert ZeroAddress();
        statusWriters[writer] = allowed;
        emit StatusWriterSet(writer, allowed);
    }

    /**
     * @notice Register a new project (claim).
     */
    function registerProject(
        string calldata registryRef,
        bytes32 pddHash,
        bytes32 polygonHash
    ) external onlyRole(roleManager.PROJECT_DEVELOPER_ROLE()) returns (uint256 projectId) {
        if (bytes(registryRef).length == 0) revert EmptyRegistryRef();

        projectId = nextProjectId++;
        _projects[projectId] = Project({
            developer: msg.sender,
            registryRef: registryRef,
            pddHash: pddHash,
            polygonHash: polygonHash,
            status: DiscrepancyTypes.ProjectStatus.Registered,
            createdAt: uint64(block.timestamp)
        });

        emit ProjectRegistered(projectId, msg.sender, registryRef, pddHash, polygonHash);
    }

    /**
     * @notice Advance a project's lifecycle status. Callable by authorized writer contracts
     *         or the regulator.
     */
    function setStatus(uint256 projectId, DiscrepancyTypes.ProjectStatus status) external {
        if (!statusWriters[msg.sender] && !_hasRole(roleManager.REGULATOR_ROLE(), msg.sender)) {
            revert NotStatusWriter(msg.sender);
        }
        if (_projects[projectId].developer == address(0)) revert ProjectNotFound(projectId);
        _projects[projectId].status = status;
        emit ProjectStatusChanged(projectId, status);
    }

    function getProject(uint256 projectId) external view returns (Project memory) {
        Project memory p = _projects[projectId];
        if (p.developer == address(0)) revert ProjectNotFound(projectId);
        return p;
    }

    function exists(uint256 projectId) external view returns (bool) {
        return _projects[projectId].developer != address(0);
    }

    function developerOf(uint256 projectId) external view returns (address) {
        return _projects[projectId].developer;
    }
}
