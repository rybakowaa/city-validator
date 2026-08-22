import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session
import httpx

from .. import models
from ..config import settings


def hash_pair(left: str, right: str) -> str:
    return hashlib.sha256(bytes.fromhex(left) + bytes.fromhex(right)).hexdigest()


def merkle_levels(leaves: list[str]) -> list[list[str]]:
    if not leaves:
        return []
    levels = [leaves]
    while len(levels[-1]) > 1:
        current = levels[-1]
        if len(current) % 2:
            current = current + [current[-1]]
        levels.append([hash_pair(current[index], current[index + 1]) for index in range(0, len(current), 2)])
    return levels


def create_audit_batch(db: Session) -> models.AuditBatch | None:
    incidents = db.scalars(
        select(models.Incident)
        .outerjoin(models.AuditLeaf, models.AuditLeaf.incident_id == models.Incident.id)
        .where(models.Incident.incident_hash.is_not(None), models.AuditLeaf.id.is_(None))
        .order_by(models.Incident.id)
    ).all()
    if not incidents:
        return None
    leaves = [incident.incident_hash for incident in incidents]
    root = merkle_levels(leaves)[-1][0]
    if settings.blockchain_mode == "evm":
        if not settings.blockchain_relayer_url or not settings.evm_contract_address:
            raise RuntimeError("EVM mode requires BLOCKCHAIN_RELAYER_URL and EVM_CONTRACT_ADDRESS")
        headers = {"Authorization": f"Bearer {settings.blockchain_relayer_key}"} if settings.blockchain_relayer_key else {}
        response = httpx.post(
            settings.blockchain_relayer_url,
            json={"contract": settings.evm_contract_address, "method": "anchorIncidentBatch", "merkle_root": f"0x{root}", "incident_count": len(incidents)},
            headers=headers,
            timeout=60,
        )
        response.raise_for_status()
        transaction_hash = response.json()["transaction_hash"]
        chain = "evm"
    else:
        receipt = hashlib.sha256(f"local:{root}:{datetime.now(timezone.utc).isoformat()}".encode()).hexdigest()
        transaction_hash = f"0x{receipt}"
        chain = "local-devnet"
    batch = models.AuditBatch(merkle_root=root, chain=chain, transaction_hash=transaction_hash)
    db.add(batch)
    db.flush()
    for index, incident in enumerate(incidents):
        db.add(models.AuditLeaf(batch_id=batch.id, incident_id=incident.id, leaf_hash=incident.incident_hash, leaf_index=index))
    return batch


def proof_for_incident(db: Session, incident_id: int) -> dict | None:
    leaf = db.scalar(select(models.AuditLeaf).where(models.AuditLeaf.incident_id == incident_id))
    if leaf is None:
        return None
    siblings = db.scalars(select(models.AuditLeaf).where(models.AuditLeaf.batch_id == leaf.batch_id).order_by(models.AuditLeaf.leaf_index)).all()
    hashes = [item.leaf_hash for item in siblings]
    levels = merkle_levels(hashes)
    index = leaf.leaf_index
    proof = []
    for level in levels[:-1]:
        padded = level if len(level) % 2 == 0 else level + [level[-1]]
        sibling_index = index - 1 if index % 2 else index + 1
        proof.append({"hash": padded[sibling_index], "position": "left" if index % 2 else "right"})
        index //= 2
    batch = db.get(models.AuditBatch, leaf.batch_id)
    return {"incident_id": incident_id, "leaf": leaf.leaf_hash, "root": batch.merkle_root, "proof": proof, "transaction_hash": batch.transaction_hash}
