import json
import logging
import time

import redis
from sqlalchemy import select

from . import models
from .config import settings
from .database import SessionLocal
from .domain import INCIDENT_TAXONOMY
from .services.ingestion import capture_camera


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("city-validator-scheduler")


def capture_cycle() -> None:
    queue = redis.from_url(settings.redis_url, decode_responses=True)
    with SessionLocal() as db:
        cameras = db.scalars(select(models.Camera).where(models.Camera.active.is_(True), models.Camera.source_url.is_not(None))).all()
        for camera in cameras:
            try:
                frame = capture_camera(db, camera)
                db.commit()
                detection: dict[str, str] = {}
                if camera.detection_roi_category in INCIDENT_TAXONOMY:
                    category = str(camera.detection_roi_category)
                    detection = {
                        "category": category,
                        "subcategory": INCIDENT_TAXONOMY[category][0],
                    }
                queue.rpush("city-validator:frames", json.dumps({"frame_id": frame.id, "detection": detection}))
                logger.info("captured camera=%s frame=%s", camera.id, frame.id)
            except Exception as exc:
                db.rollback()
                logger.warning("capture failed camera=%s: %s", camera.id, exc)


def run() -> None:
    logger.info("scheduler ready: interval=%ss", settings.capture_interval_seconds)
    while True:
        capture_cycle()
        time.sleep(settings.capture_interval_seconds)


if __name__ == "__main__":
    run()
