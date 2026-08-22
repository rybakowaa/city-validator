import json
import logging

import redis

from . import models, schemas
from .config import settings
from .database import SessionLocal
from .services.pipeline import run_detection


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("city-validator-worker")


def run() -> None:
    queue = redis.from_url(settings.redis_url, decode_responses=True)
    logger.info("worker ready: %s", settings.redis_url)
    while True:
        item = queue.blpop("city-validator:frames", timeout=30)
        if item is None:
            continue
        _, raw = item
        job = json.loads(raw)
        with SessionLocal() as db:
            frame = db.get(models.Frame, job["frame_id"])
            if frame is None:
                logger.warning("frame %s disappeared", job["frame_id"])
                continue
            observation = run_detection(db, frame, schemas.DetectionRequest.model_validate(job.get("detection", {})))
            db.commit()
            logger.info("observation %s created for frame %s", observation.id, frame.id)


if __name__ == "__main__":
    run()
