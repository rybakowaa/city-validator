from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..domain import IncidentStatus
from .geolocation import estimate_area


OPEN_STATUSES = {
    IncidentStatus.DETECTED,
    IncidentStatus.CANDIDATE,
    IncidentStatus.AWAITING_VALIDATION,
    IncidentStatus.VERIFIED,
    IncidentStatus.REPORTED,
    IncidentStatus.ACKNOWLEDGED,
}


def average_bbox(observations: list[models.Observation]) -> list[float]:
    """Stabilise AI localisation across the temporal evidence window."""
    return [
        sum(float(item.bbox[index]) for item in observations) / len(observations)
        for index in range(4)
    ]


def apply_estimated_area(incident: models.Incident, area: dict) -> None:
    incident.latitude = area["latitude"]
    incident.longitude = area["longitude"]
    incident.estimated_bearing = area["bearing"]
    incident.location_uncertainty_m = area["uncertainty_m"]
    incident.area = area["geometry"]
    incident.area_geojson = area["geojson"]


def add_status(db: Session, incident: models.Incident, status: IncidentStatus, note: str | None = None) -> None:
    incident.status = status.value
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=status.value, note=note))


def attach_or_create_incident(db: Session, observation: models.Observation) -> models.Incident | None:
    if not observation.detected:
        return None
    frame = observation.frame
    cutoff = observation.created_at - timedelta(minutes=settings.temporal_window_minutes)
    recent = db.scalars(
        select(models.Observation)
        .join(models.Frame)
        .where(
            models.Frame.camera_id == frame.camera_id,
            models.Observation.category == observation.category,
            models.Observation.subcategory == observation.subcategory,
            models.Observation.detected.is_(True),
            models.Observation.confidence >= 0.5,
            models.Observation.created_at >= cutoff,
        )
        .order_by(models.Observation.created_at.desc())
    ).all()
    existing = db.scalars(
        select(models.Incident).where(
            models.Incident.camera_id == frame.camera_id,
            models.Incident.category == observation.category,
            models.Incident.subcategory == observation.subcategory,
            models.Incident.status.in_([status.value for status in OPEN_STATUSES]),
        ).order_by(models.Incident.created_at.desc())
    ).first()
    if existing:
        observation.incident_id = existing.id
        existing.last_observed_at = frame.captured_at
        existing.confidence = sum(item.confidence for item in recent) / len(recent)
        # Evidence may keep refining an unverified candidate. Once verified, its
        # hashed evidence and location must remain immutable.
        if existing.status in {
            IncidentStatus.DETECTED.value,
            IncidentStatus.CANDIDATE.value,
            IncidentStatus.AWAITING_VALIDATION.value,
        }:
            calibration = db.scalar(select(models.CameraCalibration).where(
                models.CameraCalibration.camera_id == frame.camera_id
            ))
            area = estimate_area(
                frame.camera,
                average_bbox(recent),
                calibration.homography if calibration else None,
            )
            apply_estimated_area(existing, area)
            existing.evidence_frame_id = frame.id
        return existing
    if len(recent) < settings.temporal_min_observations:
        return None
    camera = frame.camera
    calibration = db.scalar(select(models.CameraCalibration).where(models.CameraCalibration.camera_id == camera.id))
    area = estimate_area(camera, average_bbox(recent), calibration.homography if calibration else None)
    incident = models.Incident(
        camera_id=camera.id,
        category=observation.category,
        subcategory=observation.subcategory,
        title=observation.subcategory.replace("_", " ").title(),
        status=IncidentStatus.AWAITING_VALIDATION.value,
        confidence=sum(item.confidence for item in recent) / len(recent),
        latitude=area["latitude"],
        longitude=area["longitude"],
        estimated_bearing=area["bearing"],
        location_uncertainty_m=area["uncertainty_m"],
        area=area["geometry"],
        area_geojson=area["geojson"],
        evidence_frame_id=frame.id,
        first_detected_at=min(item.frame.captured_at for item in recent),
        last_observed_at=max(item.frame.captured_at for item in recent),
    )
    db.add(incident)
    db.flush()
    apply_estimated_area(incident, area)
    for item in recent:
        item.incident_id = incident.id
    for status in (IncidentStatus.DETECTED, IncidentStatus.CANDIDATE, IncidentStatus.AWAITING_VALIDATION):
        db.add(models.IncidentStatusHistory(incident_id=incident.id, status=status.value))
    return incident
