from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, schemas
from .incidents import attach_or_create_incident
from .ingestion import read_stored_bytes
from .vision import get_vision_provider


def run_detection(db: Session, frame: models.Frame, request: schemas.DetectionRequest) -> models.Observation:
    existing = db.scalar(select(models.Observation).where(models.Observation.frame_id == frame.id))
    if existing:
        return existing
    image_bytes = read_stored_bytes(frame.storage_key) if frame.storage_key else None
    detection = get_vision_provider().analyze(request, frame.image_url, image_bytes)
    calibrated_bbox = detection.bbox
    roi_applied = False
    if (
        detection.detected
        and frame.camera.detection_roi
        and (frame.camera.detection_roi_category is None or frame.camera.detection_roi_category == detection.category)
    ):
        # A fixed-camera ROI is a one-time human calibration. The VLM still
        # decides whether an incident exists; the ROI stabilises localisation
        # when the monitored kerb occupies a small or partially cropped area.
        calibrated_bbox = [float(point) for point in frame.camera.detection_roi]
        roi_applied = True
    observation = models.Observation(
        frame_id=frame.id,
        detected=detection.detected,
        category=detection.category,
        subcategory=detection.subcategory,
        confidence=detection.confidence,
        bbox=calibrated_bbox,
        provider=detection.provider,
        model_name=detection.model_name,
        raw_output={
            **detection.raw_output,
            "cheap_detector": "passed" if detection.detected else "rejected",
            "camera_roi_applied": roi_applied,
        },
        created_at=frame.captured_at,
    )
    try:
        # API analysis and a queued worker can reach the same frame together.
        # The savepoint turns the unique frame constraint into an idempotent
        # result instead of aborting the caller's whole transaction.
        with db.begin_nested():
            db.add(observation)
            db.flush()
    except IntegrityError:
        db.expire_all()
        existing = db.scalar(select(models.Observation).where(models.Observation.frame_id == frame.id))
        if existing is not None:
            return existing
        raise
    attach_or_create_incident(db, observation)
    return observation
