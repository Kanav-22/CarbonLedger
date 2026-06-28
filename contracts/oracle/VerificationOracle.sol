// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";
import {VerificationRegistry} from "../verification/VerificationRegistry.sol";
import {ProjectRegistry} from "../registry/ProjectRegistry.sol";
import {IProofVerifier} from "./IProofVerifier.sol";

/**
 * @title VerificationOracle
 * @notice The trust-bridge sink. Off-chain, the relayer runs the committed two-transformer
 *         pipeline on the committed evidence and submits the verdict here. On-chain provenance:
 *           - modelWeightsHash must be on the regulator-managed allowlist (the model can't be
 *             swapped silently),
 *           - inputDataHash must equal the hash bound at request time (verdict bound to inputs),
 *           - an optional IProofVerifier (zkML) can gate acceptance.
 *
 *         Transport here is a permissioned relayer (ORACLE_ROLE). A Chainlink Functions consumer
 *         can replace the relayer behind the same fulfill path without other changes.
 */
contract VerificationOracle is RoleAware {
    struct Request {
        uint256 projectId;
        bytes32 inputBundleHash;
        bool exists;
        bool fulfilled;
    }

    VerificationRegistry public immutable verificationRegistry;
    ProjectRegistry public immutable projectRegistry;
    IProofVerifier public proofVerifier; // optional; address(0) => no proof required

    uint256 private _nonce;
    mapping(bytes32 => Request) public requests;
    mapping(bytes32 => bool) public allowedModelHash;

    error UnknownRequest(bytes32 requestId);
    error AlreadyFulfilled(bytes32 requestId);
    error ModelNotAllowed(bytes32 modelWeightsHash);
    error InputHashMismatch(bytes32 expected, bytes32 got);
    error ProofRejected();
    error ProjectMissing(uint256 projectId);

    event ModelAllowed(bytes32 indexed modelWeightsHash, bool allowed);
    event ProofVerifierSet(address indexed verifier);
    event VerificationRequested(
        bytes32 indexed requestId,
        uint256 indexed projectId,
        bytes32 inputBundleHash,
        address requester
    );
    event VerificationFulfilled(
        bytes32 indexed requestId,
        uint256 indexed projectId,
        DiscrepancyTypes.Grade grade,
        bytes32 modelWeightsHash
    );

    constructor(
        address roleManager_,
        address verificationRegistry_,
        address projectRegistry_
    ) RoleAware(roleManager_) {
        if (verificationRegistry_ == address(0) || projectRegistry_ == address(0)) revert ZeroAddress();
        verificationRegistry = VerificationRegistry(verificationRegistry_);
        projectRegistry = ProjectRegistry(projectRegistry_);
    }

    // --------------------------------------------------------------------------------------
    // Regulator governance
    // --------------------------------------------------------------------------------------

    /// @notice Allow/deny a model-weights hash. Commit the exact model before it can be trusted.
    function setModelAllowed(
        bytes32 modelWeightsHash,
        bool allowed
    ) external onlyRole(roleManager.REGULATOR_ROLE()) {
        allowedModelHash[modelWeightsHash] = allowed;
        emit ModelAllowed(modelWeightsHash, allowed);
    }

    /// @notice Set (or clear) the optional zkML proof verifier.
    function setProofVerifier(address verifier) external onlyRole(roleManager.REGULATOR_ROLE()) {
        proofVerifier = IProofVerifier(verifier);
        emit ProofVerifierSet(verifier);
    }

    // --------------------------------------------------------------------------------------
    // Request / fulfill
    // --------------------------------------------------------------------------------------

    /**
     * @notice Request verification for a project, binding the verdict-to-come to a specific
     *         evidence bundle hash. Callable by the project developer, an auditor, or regulator.
     */
    function requestVerification(
        uint256 projectId,
        bytes32 inputBundleHash
    ) external returns (bytes32 requestId) {
        if (!projectRegistry.exists(projectId)) revert ProjectMissing(projectId);

        bool authorized = projectRegistry.developerOf(projectId) == msg.sender ||
            _hasRole(roleManager.AUDITOR_ROLE(), msg.sender) ||
            _hasRole(roleManager.REGULATOR_ROLE(), msg.sender);
        if (!authorized) revert NotAuthorized(roleManager.AUDITOR_ROLE(), msg.sender);

        requestId = keccak256(abi.encode(projectId, inputBundleHash, msg.sender, _nonce++));
        requests[requestId] = Request({
            projectId: projectId,
            inputBundleHash: inputBundleHash,
            exists: true,
            fulfilled: false
        });

        projectRegistry.setStatus(projectId, DiscrepancyTypes.ProjectStatus.VerificationRequested);
        emit VerificationRequested(requestId, projectId, inputBundleHash, msg.sender);
    }

    /**
     * @notice Submit the off-chain verdict. Only the relayer (ORACLE_ROLE).
     * @dev The oracle stamps modelWeightsHash, inputDataHash and timestamp into the stored
     *      report itself, so the on-chain record always reflects the validated provenance.
     */
    function fulfillVerification(
        bytes32 requestId,
        DiscrepancyTypes.DiscrepancyReport calldata report,
        bytes32 modelWeightsHash,
        bytes32 inputDataHash,
        bytes calldata proof
    ) external onlyRole(roleManager.ORACLE_ROLE()) {
        Request storage req = requests[requestId];
        if (!req.exists) revert UnknownRequest(requestId);
        if (req.fulfilled) revert AlreadyFulfilled(requestId);
        if (!allowedModelHash[modelWeightsHash]) revert ModelNotAllowed(modelWeightsHash);
        if (inputDataHash != req.inputBundleHash) {
            revert InputHashMismatch(req.inputBundleHash, inputDataHash);
        }

        if (address(proofVerifier) != address(0)) {
            uint256[] memory publicInputs = new uint256[](2);
            publicInputs[0] = uint256(report.reportHash);
            publicInputs[1] = uint256(report.grade);
            if (!proofVerifier.verify(proof, publicInputs)) revert ProofRejected();
        }

        req.fulfilled = true;

        DiscrepancyTypes.DiscrepancyReport memory stored = report;
        stored.modelWeightsHash = modelWeightsHash;
        stored.inputDataHash = inputDataHash;
        stored.timestamp = uint64(block.timestamp);

        verificationRegistry.recordVerification(req.projectId, stored);
        projectRegistry.setStatus(req.projectId, DiscrepancyTypes.ProjectStatus.Verified);

        emit VerificationFulfilled(requestId, req.projectId, stored.grade, modelWeightsHash);
    }
}
