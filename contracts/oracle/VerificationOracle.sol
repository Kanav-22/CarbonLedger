// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";
import {VerificationRegistry} from "../verification/VerificationRegistry.sol";
import {ProjectRegistry} from "../registry/ProjectRegistry.sol";
import {IProofVerifier} from "./IProofVerifier.sol";

/**
 * @title VerificationOracle
 * @notice The trust-bridge sink with M-of-N verifier consensus. Multiple independent relayers
 *         (ORACLE_ROLE) each run the deterministic pipeline on the committed inputs and submit an
 *         attestation. A verdict is recorded only once `quorum` distinct verifiers agree on the
 *         exact same result (same grade + report hash + key metrics + model hash). No single relayer
 *         can push a verdict.
 *
 * Provenance per attestation:
 *  - modelWeightsHash must be on the regulator allow-list,
 *  - inputDataHash must equal the hash bound at request time,
 *  - an optional IProofVerifier (zkML) can gate acceptance.
 */
contract VerificationOracle is RoleAware {
    struct Request {
        uint256 projectId;
        bytes32 inputBundleHash;
        bool exists;
        bool finalized;
    }

    VerificationRegistry public immutable verificationRegistry;
    ProjectRegistry public immutable projectRegistry;
    IProofVerifier public proofVerifier; // optional; address(0) => no proof required

    uint256 public quorum = 1; // distinct verifiers that must agree

    uint256 private _nonce;
    mapping(bytes32 => Request) public requests;
    mapping(bytes32 => bool) public allowedModelHash;

    // requestId => verdict digest => count of distinct verifiers
    mapping(bytes32 => mapping(bytes32 => uint256)) public attestCount;
    // requestId => verifier => already attested
    mapping(bytes32 => mapping(address => bool)) public hasAttested;

    error UnknownRequest(bytes32 requestId);
    error AlreadyFinalized(bytes32 requestId);
    error AlreadyAttested(bytes32 requestId, address verifier);
    error ModelNotAllowed(bytes32 modelWeightsHash);
    error InputHashMismatch(bytes32 expected, bytes32 got);
    error ProofRejected();
    error ProjectMissing(uint256 projectId);
    error BadQuorum();

    event ModelAllowed(bytes32 indexed modelWeightsHash, bool allowed);
    event ProofVerifierSet(address indexed verifier);
    event QuorumSet(uint256 quorum);
    event VerificationRequested(
        bytes32 indexed requestId,
        uint256 indexed projectId,
        bytes32 inputBundleHash,
        address requester
    );
    event AttestationSubmitted(
        bytes32 indexed requestId,
        address indexed verifier,
        bytes32 verdictDigest,
        uint256 count,
        uint256 quorum
    );
    event VerificationFinalized(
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

    function setModelAllowed(
        bytes32 modelWeightsHash,
        bool allowed
    ) external onlyRole(roleManager.REGULATOR_ROLE()) {
        allowedModelHash[modelWeightsHash] = allowed;
        emit ModelAllowed(modelWeightsHash, allowed);
    }

    function setProofVerifier(address verifier) external onlyRole(roleManager.REGULATOR_ROLE()) {
        proofVerifier = IProofVerifier(verifier);
        emit ProofVerifierSet(verifier);
    }

    /// @notice Set how many distinct verifiers must agree before a verdict is recorded.
    function setQuorum(uint256 q) external onlyRole(roleManager.REGULATOR_ROLE()) {
        if (q == 0) revert BadQuorum();
        quorum = q;
        emit QuorumSet(q);
    }

    // --------------------------------------------------------------------------------------
    // Request / attest
    // --------------------------------------------------------------------------------------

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
            finalized: false
        });

        projectRegistry.setStatus(projectId, DiscrepancyTypes.ProjectStatus.VerificationRequested);
        emit VerificationRequested(requestId, projectId, inputBundleHash, msg.sender);
    }

    /// @dev The digest that distinct verifiers must match on (deterministic given model + inputs).
    function _verdictDigest(
        DiscrepancyTypes.DiscrepancyReport calldata report,
        bytes32 modelWeightsHash
    ) internal pure returns (bytes32) {
        return keccak256(
            abi.encode(
                report.grade,
                report.reportHash,
                report.creditInflationX,
                report.areaDeltaBps,
                report.threatOverstatementX,
                modelWeightsHash
            )
        );
    }

    /**
     * @notice Submit a verifier's attestation. When `quorum` distinct verifiers submit the same
     *         verdict digest, the verdict is recorded on-chain.
     */
    function submitAttestation(
        bytes32 requestId,
        DiscrepancyTypes.DiscrepancyReport calldata report,
        bytes32 modelWeightsHash,
        bytes32 inputDataHash,
        bytes calldata proof
    ) external onlyRole(roleManager.ORACLE_ROLE()) {
        Request storage req = requests[requestId];
        if (!req.exists) revert UnknownRequest(requestId);
        if (req.finalized) revert AlreadyFinalized(requestId);
        if (hasAttested[requestId][msg.sender]) revert AlreadyAttested(requestId, msg.sender);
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

        hasAttested[requestId][msg.sender] = true;
        bytes32 digest = _verdictDigest(report, modelWeightsHash);
        uint256 count = attestCount[requestId][digest] + 1;
        attestCount[requestId][digest] = count;
        emit AttestationSubmitted(requestId, msg.sender, digest, count, quorum);

        if (count >= quorum) {
            req.finalized = true;
            DiscrepancyTypes.DiscrepancyReport memory stored = report;
            stored.modelWeightsHash = modelWeightsHash;
            stored.inputDataHash = inputDataHash;
            stored.timestamp = uint64(block.timestamp);
            verificationRegistry.recordVerification(req.projectId, stored);
            projectRegistry.setStatus(req.projectId, DiscrepancyTypes.ProjectStatus.Verified);
            emit VerificationFinalized(requestId, req.projectId, stored.grade, modelWeightsHash);
        }
    }
}
