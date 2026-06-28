// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";
import {VerificationRegistry} from "../verification/VerificationRegistry.sol";
import {ProjectRegistry} from "../registry/ProjectRegistry.sol";
import {CarbonCredit1155} from "../token/CarbonCredit1155.sol";

/**
 * @title IssuanceGate
 * @notice The gate: credits are minted only when the on-chain verification permits it, and the
 *         minted amount is automatically capped to the satellite-observed reality.
 *
 * Policy:
 *  - Grade A/B: auto-approved.
 *  - Grade C  : material over-crediting — requires an auditor co-sign before issuance.
 *  - Grade D / Rejected / Pending: blocked.
 *  - Over-crediting cap: if the report's creditInflationX > 1.0 (claimed tCO2 exceeds observed),
 *    the requested amount is scaled down by that ratio, so reality bounds issuance.
 */
contract IssuanceGate is RoleAware, ReentrancyGuard, Pausable {
    int256 private constant SCALE = DiscrepancyTypes.SCALE;

    VerificationRegistry public immutable verificationRegistry;
    ProjectRegistry public immutable projectRegistry;
    CarbonCredit1155 public immutable credit;

    DiscrepancyTypes.Grade public maxAcceptableGrade = DiscrepancyTypes.Grade.C;
    bool public capEnabled = true;

    mapping(uint256 => bool) public auditorApproved;

    error NoVerification(uint256 projectId);
    error GradeBlocked(uint256 projectId, DiscrepancyTypes.Grade grade);
    error NeedsAuditorApproval(uint256 projectId);
    error NotProjectDeveloper(uint256 projectId, address caller);
    error ZeroAmount();

    event PolicySet(DiscrepancyTypes.Grade maxAcceptableGrade, bool capEnabled);
    event AuditorApproved(uint256 indexed projectId, address indexed auditor);
    event IssuanceRejected(uint256 indexed projectId, string reason);
    event CreditsIssued(
        uint256 indexed projectId,
        uint256 indexed tokenId,
        uint16 vintage,
        uint256 requestedAmount,
        uint256 issuedAmount,
        DiscrepancyTypes.Grade grade
    );

    constructor(
        address roleManager_,
        address verificationRegistry_,
        address projectRegistry_,
        address credit_
    ) RoleAware(roleManager_) {
        if (verificationRegistry_ == address(0) || projectRegistry_ == address(0) || credit_ == address(0)) {
            revert ZeroAddress();
        }
        verificationRegistry = VerificationRegistry(verificationRegistry_);
        projectRegistry = ProjectRegistry(projectRegistry_);
        credit = CarbonCredit1155(credit_);
    }

    // --------------------------------------------------------------------------------------
    // Regulator governance
    // --------------------------------------------------------------------------------------

    function setPolicy(
        DiscrepancyTypes.Grade maxGrade,
        bool capEnabled_
    ) external onlyRole(roleManager.REGULATOR_ROLE()) {
        maxAcceptableGrade = maxGrade;
        capEnabled = capEnabled_;
        emit PolicySet(maxGrade, capEnabled_);
    }

    function pause() external onlyRole(roleManager.REGULATOR_ROLE()) {
        _pause();
    }

    function unpause() external onlyRole(roleManager.REGULATOR_ROLE()) {
        _unpause();
    }

    // --------------------------------------------------------------------------------------
    // Auditor co-sign
    // --------------------------------------------------------------------------------------

    function auditorApprove(uint256 projectId) external onlyRole(roleManager.AUDITOR_ROLE()) {
        auditorApproved[projectId] = true;
        emit AuditorApproved(projectId, msg.sender);
    }

    // --------------------------------------------------------------------------------------
    // Issuance
    // --------------------------------------------------------------------------------------

    /**
     * @notice Issue credits for a verified project, capped to observed reality.
     * @return tokenId the minted token id.
     * @return issuedAmount the (possibly capped) amount actually minted.
     */
    function requestIssuance(
        uint256 projectId,
        uint16 vintage,
        uint256 requestedAmount,
        string calldata tokenUri
    ) external nonReentrant whenNotPaused returns (uint256 tokenId, uint256 issuedAmount) {
        if (requestedAmount == 0) revert ZeroAmount();

        address developer = projectRegistry.developerOf(projectId);
        if (
            msg.sender != developer &&
            !_hasRole(roleManager.REGULATOR_ROLE(), msg.sender)
        ) {
            revert NotProjectDeveloper(projectId, msg.sender);
        }

        if (!verificationRegistry.hasVerification(projectId)) revert NoVerification(projectId);
        DiscrepancyTypes.DiscrepancyReport memory report = verificationRegistry.getLatest(projectId);

        _checkGrade(projectId, report.grade);

        issuedAmount = _applyCap(requestedAmount, report.creditInflationX);

        tokenId = credit.mint(
            developer,
            projectId,
            vintage,
            issuedAmount,
            report.grade,
            report.reportHash,
            tokenUri
        );

        projectRegistry.setStatus(projectId, DiscrepancyTypes.ProjectStatus.Issued);
        emit CreditsIssued(projectId, tokenId, vintage, requestedAmount, issuedAmount, report.grade);
    }

    // --------------------------------------------------------------------------------------
    // Internal policy
    // --------------------------------------------------------------------------------------

    function _checkGrade(uint256 projectId, DiscrepancyTypes.Grade grade) internal view {
        // Pending or anything worse than the policy max is blocked outright.
        if (grade == DiscrepancyTypes.Grade.Pending || uint8(grade) > uint8(maxAcceptableGrade)) {
            revert GradeBlocked(projectId, grade);
        }
        // Grade C requires an explicit auditor co-sign.
        if (grade == DiscrepancyTypes.Grade.C && !auditorApproved[projectId]) {
            revert NeedsAuditorApproval(projectId);
        }
    }

    /// @dev If claimed tCO2 exceeds observed (creditInflationX > 1.0), scale the amount down.
    function _applyCap(uint256 requestedAmount, int256 creditInflationX) internal view returns (uint256) {
        if (!capEnabled || creditInflationX <= SCALE) {
            return requestedAmount;
        }
        return (requestedAmount * uint256(SCALE)) / uint256(creditInflationX);
    }

    /// @notice Preview the amount that would be issued for a project given a requested amount.
    function previewIssuance(
        uint256 projectId,
        uint256 requestedAmount
    ) external view returns (uint256 issuedAmount, DiscrepancyTypes.Grade grade) {
        DiscrepancyTypes.DiscrepancyReport memory report = verificationRegistry.getLatest(projectId);
        grade = report.grade;
        issuedAmount = _applyCap(requestedAmount, report.creditInflationX);
    }
}
