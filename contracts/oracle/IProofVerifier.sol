// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title IProofVerifier
 * @notice Optional hook for cryptographic verification of the off-chain ML verdict (zkML).
 *         The default deployment is AlwaysTrueVerifier; a future EZKL-generated verifier for the
 *         (tiny) grading model can be slotted in without touching the rest of the system.
 */
interface IProofVerifier {
    function verify(bytes calldata proof, uint256[] calldata publicInputs) external view returns (bool);
}

/**
 * @title AlwaysTrueVerifier
 * @notice No-op verifier used while the trust bridge relies on the relayer + model-hash
 *         commitment (not zkML). Returns true regardless of input.
 */
contract AlwaysTrueVerifier is IProofVerifier {
    function verify(bytes calldata, uint256[] calldata) external pure returns (bool) {
        return true;
    }
}
