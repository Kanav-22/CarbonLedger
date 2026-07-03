// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {IProofVerifier} from "./IProofVerifier.sol";

/**
 * @title AttestationVerifier
 * @notice Confidential-computing / TEE attestation path for the trust bridge.
 *
 * The threat model this addresses is *secrecy of a proprietary evidence model* (e.g. a
 * biomass/carbon-density model the operator does not want to open-source). A trusted execution
 * environment runs the committed pipeline on inputs that may include that secret model, and
 * signs the *public* verdict --- the report hash and grade that the oracle exposes as
 * publicInputs. This contract verifies that signature on-chain, so a verdict is accepted only
 * if it came from an allow-listed attesting environment, without the secret ever going on-chain.
 *
 * IMPORTANT distinction (stated in the paper): this is an INTEGRITY/PROVENANCE guarantee ---
 * the verdict came from the attested environment --- and a companion to a zkML proof (which
 * would attest the *computation* through the same IProofVerifier interface). Neither proves the
 * INPUTS are true; input authenticity rests on the separate rule that the developer does not
 * supply the evidence. Confidential computing protects secret inputs; zkML proves correct
 * computation; input-provenance keeps the inputs honest. All three are complementary.
 */
contract AttestationVerifier is IProofVerifier {
    address public owner;
    mapping(address => bool) public trustedAttester;

    event AttesterSet(address indexed attester, bool trusted);
    event OwnerTransferred(address indexed from, address indexed to);

    error NotOwner();

    constructor(address attester) {
        owner = msg.sender;
        if (attester != address(0)) {
            trustedAttester[attester] = true;
            emit AttesterSet(attester, true);
        }
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    function setAttester(address attester, bool trusted) external onlyOwner {
        trustedAttester[attester] = trusted;
        emit AttesterSet(attester, trusted);
    }

    function transferOwnership(address to) external onlyOwner {
        emit OwnerTransferred(owner, to);
        owner = to;
    }

    /// @notice The message an attester signs: the eth-signed hash of the oracle's publicInputs
    ///         (reportHash, grade). Exposed so the relayer/enclave can produce a matching signature.
    function attestationDigest(uint256[] calldata publicInputs) public pure returns (bytes32) {
        bytes32 h = keccak256(abi.encodePacked(publicInputs));
        return keccak256(abi.encodePacked("\x19Ethereum Signed Message:\n32", h));
    }

    /// @inheritdoc IProofVerifier
    /// @dev `proof` is a 65-byte ECDSA signature over attestationDigest(publicInputs).
    function verify(bytes calldata proof, uint256[] calldata publicInputs)
        external
        view
        returns (bool)
    {
        address signer = _recover(attestationDigest(publicInputs), proof);
        return signer != address(0) && trustedAttester[signer];
    }

    function _recover(bytes32 hash, bytes calldata sig) internal pure returns (address) {
        if (sig.length != 65) return address(0);
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := calldataload(sig.offset)
            s := calldataload(add(sig.offset, 32))
            v := byte(0, calldataload(add(sig.offset, 64)))
        }
        if (v < 27) v += 27;
        if (v != 27 && v != 28) return address(0);
        // reject high-s malleable signatures
        if (uint256(s) > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0) {
            return address(0);
        }
        return ecrecover(hash, v, r, s);
    }
}
