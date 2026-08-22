import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..domain import IncidentStatus, ValidationKind


def canonical_incident_hash(incident: models.Incident) -> str:
    payload = {
        "id": incident.id,
        "category": incident.category,
        "subcategory": incident.subcategory,
        "latitude": round(incident.latitude, 7),
        "longitude": round(incident.longitude, 7),
        "verified_at": incident.verified_at.isoformat() if incident.verified_at else None,
        "evidence_frame_id": incident.evidence_frame_id,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def apply_consensus(db: Session, incident: models.Incident, kind: ValidationKind) -> tuple[float, float]:
    validations = db.scalars(
        select(models.Validation).where(
            models.Validation.incident_id == incident.id,
            models.Validation.kind == kind.value,
        )
    ).all()
    yes_weight = sum(item.trust_weight for item in validations if item.answer)
    no_weight = sum(item.trust_weight for item in validations if not item.answer)
    if len(validations) < settings.consensus_min_votes:
        return yes_weight, no_weight
    total = yes_weight + no_weight
    yes_ratio = yes_weight / total if total else 0
    no_ratio = no_weight / total if total else 0
    now = datetime.now(timezone.utc)
    next_status: IncidentStatus | None = None
    if kind == ValidationKind.DETECTION:
        if yes_ratio >= settings.consensus_threshold:
            next_status = IncidentStatus.VERIFIED
            incident.verified_at = now
            incident.incident_hash = canonical_incident_hash(incident)
        elif no_ratio >= settings.consensus_threshold:
            next_status = IncidentStatus.REJECTED
    else:
        # The resolution question is "Is this problem still here?"; NO means resolved.
        if no_ratio >= settings.consensus_threshold:
            next_status = IncidentStatus.RESOLVED
            incident.resolved_at = now
        elif yes_ratio >= settings.consensus_threshold:
            next_status = IncidentStatus.VERIFIED
    if next_status and incident.status != next_status.value:
        incident.status = next_status.value
        db.add(models.IncidentStatusHistory(incident_id=incident.id, status=next_status.value))
    return yes_weight, no_weight


def award_validation(db: Session, user: models.User, validation: models.Validation) -> None:
    user.contributions += 1
    user.gem_balance += validation.reward_gem
    user.level = 1 + user.contributions // 25
    db.add(models.GemTransaction(
        user_id=user.id,
        amount=validation.reward_gem,
        reason=f"{validation.kind.lower()} validation",
        validation_id=validation.id,
    ))
    if validation.is_gold and validation.known_answer is not None:
        user.gold_total += 1
        if validation.answer == validation.known_answer:
            user.gold_correct += 1
            user.reputation = min(1000, user.reputation + 4)
        else:
            user.reputation = max(0, user.reputation - 8)
        user.accuracy = user.gold_correct / user.gold_total
        user.trust_weight = max(0.2, min(2.4, 0.3 + user.accuracy * 1.7 + user.contributions / 1000))
