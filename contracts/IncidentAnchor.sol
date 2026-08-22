// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Audit layer only: no images, personal data, votes or exact user locations.
contract IncidentAnchor {
    address public immutable owner;
    mapping(bytes32 => uint256) public anchoredAt;

    event IncidentBatchAnchored(bytes32 indexed merkleRoot, uint256 incidentCount, uint256 timestamp);
    event ReputationEpochAnchored(bytes32 indexed merkleRoot, uint256 indexed epoch, uint256 timestamp);

    error NotOwner();
    error AlreadyAnchored();

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    function anchorIncidentBatch(bytes32 merkleRoot, uint256 incidentCount) external onlyOwner {
        if (anchoredAt[merkleRoot] != 0) revert AlreadyAnchored();
        anchoredAt[merkleRoot] = block.timestamp;
        emit IncidentBatchAnchored(merkleRoot, incidentCount, block.timestamp);
    }

    function anchorReputationEpoch(bytes32 merkleRoot, uint256 epoch) external onlyOwner {
        if (anchoredAt[merkleRoot] != 0) revert AlreadyAnchored();
        anchoredAt[merkleRoot] = block.timestamp;
        emit ReputationEpochAnchored(merkleRoot, epoch, block.timestamp);
    }
}
