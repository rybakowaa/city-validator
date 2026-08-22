from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models
from ..domain import ValidationKind
from ..schemas import IncidentResponse


def incident_response(db: Session, incident: models.Incident) -> IncidentResponse:
    kind = ValidationKind.RESOLUTION.value if incident.status == "AWAITING_RESOLUTION_VALIDATION" else ValidationKind.DETECTION.value
    yes = db.scalar(select(func.coalesce(func.sum(models.Validation.trust_weight), 0.0)).where(
        models.Validation.incident_id == incident.id, models.Validation.kind == kind, models.Validation.answer.is_(True)
    ))
    no = db.scalar(select(func.coalesce(func.sum(models.Validation.trust_weight), 0.0)).where(
        models.Validation.incident_id == incident.id, models.Validation.kind == kind, models.Validation.answer.is_(False)
    ))
    evidence_observation = db.scalar(select(models.Observation).where(
        models.Observation.frame_id == incident.evidence_frame_id
    ))
    return IncidentResponse(
        id=incident.id,
        camera_id=incident.camera_id,
        camera_name=incident.camera.name,
        camera_source=incident.camera.source,
        camera_latitude=incident.camera.latitude,
        camera_longitude=incident.camera.longitude,
        camera_heading=incident.camera.heading,
        camera_fov=incident.camera.horizontal_fov,
        category=incident.category,
        subcategory=incident.subcategory,
        title=incident.title,
        status=incident.status,
        confidence=incident.confidence,
        latitude=incident.latitude,
        longitude=incident.longitude,
        estimated_bearing=incident.estimated_bearing,
        location_uncertainty_m=incident.location_uncertainty_m,
        area=incident.area_geojson,
        evidence_frame_id=incident.evidence_frame_id,
        evidence_image_url=incident.evidence_frame.image_url,
        evidence_width=incident.evidence_frame.width,
        evidence_height=incident.evidence_frame.height,
        ai_bbox=evidence_observation.bbox if evidence_observation else None,
        ai_provider=evidence_observation.provider if evidence_observation else None,
        ai_model=evidence_observation.model_name if evidence_observation else None,
        first_detected_at=incident.first_detected_at,
        last_observed_at=incident.last_observed_at,
        verified_at=incident.verified_at,
        resolved_at=incident.resolved_at,
        incident_hash=incident.incident_hash,
        votes_yes=float(yes or 0),
        votes_no=float(no or 0),
    )
