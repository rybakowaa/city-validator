from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models


SIMULATION_CAMERAS = (
    {
        "name": "GEMM Sim Cam 01 · Westminster waste",
        "path": "/cameras/waste-camera.png",
        "latitude": 51.5074,
        "longitude": -0.1278,
        "heading": 118.0,
        "horizontal_fov": 82.0,
    },
    {
        "name": "GEMM Sim Cam 02 · Southwark road",
        "path": "/cameras/road-camera.png",
        "latitude": 51.5055,
        "longitude": -0.0910,
        "heading": 218.0,
        "horizontal_fov": 88.0,
    },
)


def ensure_simulation_cameras(db: Session, base_url: str) -> list[models.Camera]:
    """Idempotently register Docker-hosted camera feeds for the local live pipeline."""
    cameras = []
    for definition in SIMULATION_CAMERAS:
        source_url = f"{base_url.rstrip('/')}{definition['path']}"
        camera = db.scalar(select(models.Camera).where(models.Camera.source_url == source_url))
        values = {key: value for key, value in definition.items() if key != "path"}
        if camera is None:
            camera = models.Camera(
                **values,
                source="simulation",
                source_url=source_url,
                active=True,
            )
            db.add(camera)
        else:
            for key, value in values.items():
                setattr(camera, key, value)
            camera.source = "simulation"
            camera.active = True
        cameras.append(camera)
    db.commit()
    return cameras
