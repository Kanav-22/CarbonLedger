// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {ERC1155} from "@openzeppelin/contracts/token/ERC1155/ERC1155.sol";
import {ERC1155Supply} from "@openzeppelin/contracts/token/ERC1155/extensions/ERC1155Supply.sol";
import {ERC1155URIStorage} from "@openzeppelin/contracts/token/ERC1155/extensions/ERC1155URIStorage.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {RoleAware} from "../access/RoleAware.sol";
import {DiscrepancyTypes} from "../libraries/DiscrepancyTypes.sol";

/**
 * @title CarbonCredit1155
 * @notice The settlement spine: issuance, transfer, and retirement of carbon credits with an
 *         immutable on-chain audit trail. Each tokenId bundles a project + vintage and carries
 *         the integrity grade and the hash of the discrepancy report that authorized it.
 *
 * Lifecycle:
 *  - mint    : only the IssuanceGate, after a passing on-chain verification.
 *  - transfer: standard ERC-1155 (blocked while a token is frozen).
 *  - retire  : burn + permanent retirement record (the offset is "spent").
 *  - freeze  : MONITOR/REGULATOR action on a detected reversal — blocks further movement.
 */
contract CarbonCredit1155 is ERC1155URIStorage, ERC1155Supply, RoleAware, ReentrancyGuard {
    struct CreditMeta {
        uint256 projectId;
        uint16 vintage;
        DiscrepancyTypes.Grade grade;
        bytes32 reportHash;
        bool exists;
        bool frozen;
    }

    struct Retirement {
        address by;
        address beneficiary;
        uint256 amount;
        string note;
        uint64 timestamp;
    }

    address public issuanceGate;

    mapping(uint256 => CreditMeta) public creditMeta;
    mapping(uint256 => Retirement[]) private _retirements;
    mapping(uint256 => uint256) public totalRetired;

    error OnlyIssuanceGate(address caller);
    error TokenFrozen(uint256 tokenId);
    error UnknownToken(uint256 tokenId);
    error GateAlreadySet();

    event IssuanceGateSet(address indexed gate);
    event CreditsIssued(
        uint256 indexed tokenId,
        uint256 indexed projectId,
        uint16 vintage,
        uint256 amount,
        DiscrepancyTypes.Grade grade,
        address to
    );
    event CreditRetired(
        uint256 indexed tokenId,
        address indexed by,
        address indexed beneficiary,
        uint256 amount,
        string note
    );
    event CreditFrozen(uint256 indexed tokenId, bool frozen, string reason);

    constructor(address roleManager_, string memory baseUri) ERC1155(baseUri) RoleAware(roleManager_) {}

    // --------------------------------------------------------------------------------------
    // Wiring
    // --------------------------------------------------------------------------------------

    /// @notice One-time wiring of the IssuanceGate (the only minter). Regulator-governed.
    function setIssuanceGate(address gate) external onlyRole(roleManager.REGULATOR_ROLE()) {
        if (issuanceGate != address(0)) revert GateAlreadySet();
        if (gate == address(0)) revert ZeroAddress();
        issuanceGate = gate;
        emit IssuanceGateSet(gate);
    }

    // --------------------------------------------------------------------------------------
    // Token id helper
    // --------------------------------------------------------------------------------------

    /// @notice Deterministic tokenId from project + vintage year.
    function tokenIdFor(uint256 projectId, uint16 vintage) public pure returns (uint256) {
        return (projectId << 16) | uint256(vintage);
    }

    // --------------------------------------------------------------------------------------
    // Issuance (gate only)
    // --------------------------------------------------------------------------------------

    /**
     * @notice Mint credits for a verified project. Only callable by the IssuanceGate.
     */
    function mint(
        address to,
        uint256 projectId,
        uint16 vintage,
        uint256 amount,
        DiscrepancyTypes.Grade grade,
        bytes32 reportHash,
        string calldata tokenUri
    ) external returns (uint256 tokenId) {
        if (msg.sender != issuanceGate) revert OnlyIssuanceGate(msg.sender);

        tokenId = tokenIdFor(projectId, vintage);
        CreditMeta storage meta = creditMeta[tokenId];
        if (!meta.exists) {
            meta.projectId = projectId;
            meta.vintage = vintage;
            meta.exists = true;
        }
        meta.grade = grade;
        meta.reportHash = reportHash;

        _mint(to, tokenId, amount, "");
        if (bytes(tokenUri).length != 0) {
            _setURI(tokenId, tokenUri);
        }

        emit CreditsIssued(tokenId, projectId, vintage, amount, grade, to);
    }

    // --------------------------------------------------------------------------------------
    // Retirement
    // --------------------------------------------------------------------------------------

    /**
     * @notice Retire (burn) credits, recording the retirement permanently. The offset is spent.
     */
    function retire(
        uint256 tokenId,
        uint256 amount,
        address beneficiary,
        string calldata note
    ) external nonReentrant {
        if (!creditMeta[tokenId].exists) revert UnknownToken(tokenId);
        // _burn enforces balance; frozen check happens in _update.
        _burn(msg.sender, tokenId, amount);

        totalRetired[tokenId] += amount;
        _retirements[tokenId].push(
            Retirement({
                by: msg.sender,
                beneficiary: beneficiary,
                amount: amount,
                note: note,
                timestamp: uint64(block.timestamp)
            })
        );

        emit CreditRetired(tokenId, msg.sender, beneficiary, amount, note);
    }

    function retirementsOf(uint256 tokenId) external view returns (Retirement[] memory) {
        return _retirements[tokenId];
    }

    // --------------------------------------------------------------------------------------
    // Reversal handling (freeze)
    // --------------------------------------------------------------------------------------

    /// @notice Freeze/unfreeze a token on a reversal. MONITOR or REGULATOR only.
    function setFrozen(uint256 tokenId, bool frozen, string calldata reason) external {
        if (
            !_hasRole(roleManager.MONITOR_ROLE(), msg.sender) &&
            !_hasRole(roleManager.REGULATOR_ROLE(), msg.sender)
        ) {
            revert NotAuthorized(roleManager.MONITOR_ROLE(), msg.sender);
        }
        if (!creditMeta[tokenId].exists) revert UnknownToken(tokenId);
        creditMeta[tokenId].frozen = frozen;
        emit CreditFrozen(tokenId, frozen, reason);
    }

    function isFrozen(uint256 tokenId) external view returns (bool) {
        return creditMeta[tokenId].frozen;
    }

    // --------------------------------------------------------------------------------------
    // Overrides
    // --------------------------------------------------------------------------------------

    /// @dev Blocks any movement (transfer or retire) of a frozen token; minting is unaffected.
    function _update(
        address from,
        address to,
        uint256[] memory ids,
        uint256[] memory values
    ) internal override(ERC1155, ERC1155Supply) {
        if (from != address(0)) {
            for (uint256 i = 0; i < ids.length; i++) {
                if (creditMeta[ids[i]].frozen) revert TokenFrozen(ids[i]);
            }
        }
        super._update(from, to, ids, values);
    }

    function uri(uint256 id) public view override(ERC1155, ERC1155URIStorage) returns (string memory) {
        return super.uri(id);
    }
}
