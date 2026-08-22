import hashlib
import json
import secrets
from io import BytesIO
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageDraw

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import redis
import boto3
import httpx

from . import models, schemas
from .config import settings
from .database import Base, SessionLocal, engine, get_db
from .domain import INCIDENT_TAXONOMY, IncidentStatus, ValidationKind
from .security import create_token, get_current_user, hash_password, verify_password
from .services.consensus import apply_consensus, award_validation
from .services.calibration import calculate_homography
from .services.geolocation import distance_meters, estimate_area
from .services.incidents import attach_or_create_incident
from .services.ingestion import capture_camera, frame_from_bytes
from .services.proofs import create_audit_batch, proof_for_incident
from .services.prediction import build_risk_zones
from .services.pipeline import run_detection
from .services.reporting import create_report, submit_report
from .services.serialization import incident_response
from .services.simulation import ensure_simulation_cameras
from .services.vision import DemoVisionProvider, get_vision_provider


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.image_storage_path).mkdir(parents=True, exist_ok=True)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Base.metadata.create_all(bind=engine)
    # create_all intentionally preserves data; these additive migrations keep old dev volumes compatible.
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS is_gold_sample BOOLEAN NOT NULL DEFAULT FALSE"))
        connection.execute(text("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS gold_answer BOOLEAN"))
        connection.execute(text("ALTER TABLE authorities ADD COLUMN IF NOT EXISTS ons_code VARCHAR(20)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_authorities_ons_code ON authorities (ons_code)"))
        connection.execute(text("ALTER TABLE authorities ADD COLUMN IF NOT EXISTS boundary geometry(GEOMETRY,4326)"))
        connection.execute(text("ALTER TABLE authorities ADD COLUMN IF NOT EXISTS boundary_source VARCHAR(1000)"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS location_accuracy_m DOUBLE PRECISION"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS distance_to_incident_m DOUBLE PRECISION"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS location_mode VARCHAR(30)"))
        connection.execute(text("ALTER TABLE validations ADD COLUMN IF NOT EXISTS is_onsite BOOLEAN NOT NULL DEFAULT FALSE"))
    with SessionLocal() as db:
        if settings.simulation_camera_base_url:
            ensure_simulation_cameras(db, settings.simulation_camera_base_url)
        for authority in db.scalars(select(models.Authority)).all():
            authority.categories = list(INCIDENT_TAXONOMY)
        db.commit()
    yield


app = FastAPI(title="City Validator API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/evidence", StaticFiles(directory=settings.image_storage_path, check_dir=False), name="evidence")


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok", "ai_provider": settings.ai_provider, "blockchain_mode": settings.blockchain_mode}


@app.get("/taxonomy", tags=["system"])
def taxonomy():
    return INCIDENT_TAXONOMY


@app.get("/system/integrations", tags=["system"])
def integration_status(db: Session = Depends(get_db)):
    camera_sources = db.scalar(select(func.count(models.Camera.id)).where(
        models.Camera.active.is_(True), models.Camera.source_url.is_not(None)
    )) or 0
    official_authorities = db.scalar(select(func.count(models.Authority.id)).where(
        models.Authority.ons_code.is_not(None), models.Authority.boundary.is_not(None)
    )) or 0
    checks: dict[str, dict] = {
        "map": {"status": "ready", "provider": "MapLibre + OpenStreetMap"},
        "camera_sources": {"status": "configured" if camera_sources else "awaiting_licensed_source", "active_direct_sources": camera_sources},
        "authorities": {"status": "ready" if official_authorities >= 33 else "sync_required", "official_boundaries": official_authorities},
        "reporting": {"status": "dry_run" if settings.reporting_mode == "demo" else "configured", "mode": settings.reporting_mode},
        "rewards": {"status": "mock" if not settings.reward_webhook_url else "configured"},
        "prediction": {"status": "simulation", "zones": 6, "engine": "history-aware demo forecast"},
    }
    try:
        checks["redis"] = {"status": "ready" if redis.from_url(settings.redis_url).ping() else "error"}
    except Exception as exc:
        checks["redis"] = {"status": "error", "detail": str(exc)}
    try:
        tags = httpx.get(f"{settings.ollama_url.rstrip('/')}/api/tags", timeout=5).json().get("models", [])
        checks["ai"] = {"status": "ready" if any(settings.ollama_model in item.get("name", "") for item in tags) else "model_missing", "provider": settings.ai_provider, "model": settings.ollama_model}
    except Exception as exc:
        checks["ai"] = {"status": "error", "detail": str(exc)}
    try:
        client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, aws_access_key_id=settings.s3_access_key, aws_secret_access_key=settings.s3_secret_key)
        client.head_bucket(Bucket=settings.s3_bucket)
        checks["storage"] = {"status": "ready", "mode": settings.storage_mode, "bucket": settings.s3_bucket}
    except Exception as exc:
        checks["storage"] = {"status": "error", "detail": str(exc)}
    try:
        relayer_health = settings.blockchain_relayer_url.rsplit("/", 1)[0] + "/health" if settings.blockchain_relayer_url else None
        response = httpx.get(relayer_health, timeout=5) if relayer_health else None
        checks["blockchain"] = {"status": "ready" if response and response.is_success else "local", "mode": settings.blockchain_mode, "contract": settings.evm_contract_address}
    except Exception as exc:
        checks["blockchain"] = {"status": "error", "detail": str(exc)}
    return checks


@app.post("/cameras", response_model=schemas.CameraResponse, status_code=201, tags=["cameras"])
def create_camera(camera: schemas.CameraCreate, db: Session = Depends(get_db)):
    record = models.Camera(**camera.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@app.get("/cameras", response_model=list[schemas.CameraResponse], tags=["cameras"])
def get_cameras(db: Session = Depends(get_db)):
    return db.scalars(select(models.Camera).order_by(models.Camera.id)).all()


@app.post("/cameras/{camera_id}/calibration", tags=["cameras"])
def calibrate_camera(camera_id: int, control_points: list[dict], db: Session = Depends(get_db)):
    if db.get(models.Camera, camera_id) is None:
        raise HTTPException(404, "Camera not found")
    try:
        homography = calculate_homography(control_points)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(422, str(exc))
    calibration = db.scalar(select(models.CameraCalibration).where(models.CameraCalibration.camera_id == camera_id))
    if calibration is None:
        calibration = models.CameraCalibration(camera_id=camera_id, control_points=control_points, homography=homography)
        db.add(calibration)
    else:
        calibration.control_points = control_points
        calibration.homography = homography
        calibration.calibrated_at = datetime.now(timezone.utc)
    db.commit()
    return {"camera_id": camera_id, "control_points": control_points, "homography": homography, "status": "saved"}


@app.post("/cameras/{camera_id}/capture", response_model=schemas.FrameResponse, status_code=201, tags=["frames"])
def capture(camera_id: int, db: Session = Depends(get_db)):
    camera = db.get(models.Camera, camera_id)
    if camera is None:
        raise HTTPException(404, "Camera not found")
    frame = capture_camera(db, camera)
    db.commit()
    db.refresh(frame)
    return frame


@app.post("/cameras/{camera_id}/frames/upload", response_model=schemas.FrameResponse, status_code=201, tags=["frames"])
async def upload_frame(camera_id: int, image: UploadFile = File(...), db: Session = Depends(get_db)):
    camera = db.get(models.Camera, camera_id)
    if camera is None:
        raise HTTPException(404, "Camera not found")
    content = await image.read(12 * 1024 * 1024 + 1)
    frame = frame_from_bytes(db, camera, content, metadata={"filename": image.filename, "content_type": image.content_type})
    db.commit()
    db.refresh(frame)
    return frame


@app.post(
    "/cameras/{camera_id}/scan",
    response_model=schemas.PhotoScanResponse,
    status_code=201,
    tags=["ai"],
)
async def scan_camera_photo(camera_id: int, image: UploadFile = File(...), db: Session = Depends(get_db)):
    """Store a photo, scan it with the configured VLM, and project its bbox onto the map."""
    camera = db.get(models.Camera, camera_id)
    if camera is None:
        raise HTTPException(404, "Camera not found")
    content = await image.read(12 * 1024 * 1024 + 1)
    frame = frame_from_bytes(
        db,
        camera,
        content,
        metadata={"filename": image.filename, "content_type": image.content_type, "scan": True},
    )
    observation = run_detection(db, frame, schemas.DetectionRequest())
    suggested_area = None
    if observation.detected:
        calibration = db.scalar(select(models.CameraCalibration).where(
            models.CameraCalibration.camera_id == camera.id
        ))
        area = estimate_area(camera, observation.bbox, calibration.homography if calibration else None)
        suggested_area = schemas.ScanAreaResponse(
            latitude=area["latitude"],
            longitude=area["longitude"],
            bearing=area["bearing"],
            uncertainty_m=area["uncertainty_m"],
            geometry=area["geojson"],
        )
    db.commit()
    db.refresh(frame)
    db.refresh(observation)
    return schemas.PhotoScanResponse(
        frame=schemas.FrameResponse.model_validate(frame),
        observation=schemas.ObservationResponse.model_validate(observation),
        suggested_area=suggested_area,
        incident_id=observation.incident_id,
    )


@app.get("/frames", response_model=list[schemas.FrameResponse], tags=["frames"])
def get_frames(camera_id: int | None = None, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    query = select(models.Frame).order_by(models.Frame.captured_at.desc()).limit(limit)
    if camera_id is not None:
        query = query.where(models.Frame.camera_id == camera_id)
    return db.scalars(query).all()


@app.post("/frames/{frame_id}/analyze", response_model=schemas.ObservationResponse, status_code=201, tags=["ai"])
def analyze_frame(frame_id: int, request: schemas.DetectionRequest, db: Session = Depends(get_db)):
    frame = db.get(models.Frame, frame_id)
    if frame is None:
        raise HTTPException(404, "Frame not found")
    if db.scalar(select(models.Observation).where(models.Observation.frame_id == frame_id)):
        raise HTTPException(409, "Frame has already been analyzed")
    observation = run_detection(db, frame, request)
    db.commit()
    db.refresh(observation)
    return observation


@app.post("/frames/{frame_id}/enqueue", status_code=202, tags=["frames"])
def enqueue_frame(frame_id: int, request: schemas.DetectionRequest, db: Session = Depends(get_db)):
    if db.get(models.Frame, frame_id) is None:
        raise HTTPException(404, "Frame not found")
    try:
        queue = redis.from_url(settings.redis_url, decode_responses=True)
        queue.rpush("city-validator:frames", json.dumps({"frame_id": frame_id, "detection": request.model_dump()}))
    except redis.RedisError as exc:
        raise HTTPException(503, f"Queue unavailable: {exc}")
    return {"frame_id": frame_id, "status": "QUEUED"}


@app.post("/frames/{frame_id}/label", status_code=201, tags=["evaluation"])
def label_frame(frame_id: int, label: schemas.EvaluationLabelCreate, db: Session = Depends(get_db)):
    if db.get(models.Frame, frame_id) is None:
        raise HTTPException(404, "Frame not found")
    record = db.scalar(select(models.EvaluationLabel).where(models.EvaluationLabel.frame_id == frame_id))
    if record is None:
        record = models.EvaluationLabel(frame_id=frame_id, **label.model_dump())
        db.add(record)
    else:
        for key, value in label.model_dump().items():
            setattr(record, key, value)
    db.commit()
    return {"frame_id": frame_id, "label": label.model_dump()}


@app.get("/evaluation/metrics", response_model=schemas.EvaluationMetrics, tags=["evaluation"])
def evaluation_metrics(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.EvaluationLabel.waste_present, models.Observation.detected)
        .join(models.Observation, models.Observation.frame_id == models.EvaluationLabel.frame_id)
    ).all()
    tp = sum(truth and prediction for truth, prediction in rows)
    fp = sum((not truth) and prediction for truth, prediction in rows)
    fn = sum(truth and (not prediction) for truth, prediction in rows)
    return schemas.EvaluationMetrics(
        total=len(rows),
        precision=tp / (tp + fp) if tp + fp else 0,
        recall=tp / (tp + fn) if tp + fn else 0,
        true_positive=tp,
        false_positive=fp,
        false_negative=fn,
    )


@app.get("/incidents", response_model=list[schemas.IncidentResponse], tags=["incidents"])
def get_incidents(
    status: str | None = None,
    category: str | None = None,
    include_resolved: bool = False,
    db: Session = Depends(get_db),
):
    query = select(models.Incident).order_by(models.Incident.created_at.desc())
    if status:
        query = query.where(models.Incident.status == status)
    elif not include_resolved:
        query = query.where(models.Incident.status.not_in([IncidentStatus.RESOLVED.value, IncidentStatus.REJECTED.value]))
    if category:
        query = query.where(models.Incident.category == category)
    return [incident_response(db, item) for item in db.scalars(query).all()]


@app.get("/incidents/{incident_id}", response_model=schemas.IncidentResponse, tags=["incidents"])
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    incident = db.get(models.Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return incident_response(db, incident)


@app.get("/incidents/{incident_id}/history", tags=["incidents"])
def get_incident_history(incident_id: int, db: Session = Depends(get_db)):
    rows = db.scalars(select(models.IncidentStatusHistory).where(
        models.IncidentStatusHistory.incident_id == incident_id
    ).order_by(models.IncidentStatusHistory.created_at)).all()
    return [{"status": item.status, "note": item.note, "created_at": item.created_at} for item in rows]


@app.get("/predictions/zones", response_model=list[schemas.RiskZoneResponse], tags=["prediction"])
def prediction_zones(db: Session = Depends(get_db)):
    return build_risk_zones(db)


@app.get("/predictions/recommendations", response_model=list[schemas.RiskZoneResponse], tags=["prediction"])
def prediction_recommendations(db: Session = Depends(get_db)):
    return build_risk_zones(db)


ONS_LONDON_BOROUGHS_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Local_Authority_Districts_DEC_2025_Boundaries_UK_BSC/FeatureServer/0/query"
)


@app.post("/authorities/sync-london", tags=["reporting"])
def sync_london_authorities(db: Session = Depends(get_db)):
    response = httpx.get(ONS_LONDON_BOROUGHS_URL, params={
        "where": "LAD25CD LIKE 'E09%'",
        "outFields": "LAD25CD,LAD25NM",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
    }, timeout=60)
    response.raise_for_status()
    features = response.json().get("features", [])
    for feature in features:
        properties = feature["properties"]
        authority = db.scalar(select(models.Authority).where(models.Authority.ons_code == properties["LAD25CD"]))
        if authority is None:
            authority = db.scalar(select(models.Authority).where(
                models.Authority.ons_code.is_(None),
                models.Authority.borough == properties["LAD25NM"],
            ).order_by(models.Authority.id))
        geometry = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(feature["geometry"])), 4326)
        if authority is None:
            authority = models.Authority(
                name=f"{properties['LAD25NM']} Council",
                borough=properties["LAD25NM"],
                ons_code=properties["LAD25CD"],
                categories=list(INCIDENT_TAXONOMY),
                boundary=geometry,
                boundary_source=ONS_LONDON_BOROUGHS_URL,
            )
            db.add(authority)
        else:
            authority.name = f"{properties['LAD25NM']} Council"
            authority.borough = properties["LAD25NM"]
            authority.ons_code = properties["LAD25CD"]
            authority.boundary = geometry
            authority.boundary_source = ONS_LONDON_BOROUGHS_URL
        authority.categories = list(INCIDENT_TAXONOMY)
    db.commit()
    return {"status": "synced", "authorities": len(features), "source": "ONS December 2025 boundaries"}


@app.get("/authorities", tags=["reporting"])
def get_authorities(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.Authority).order_by(models.Authority.borough)).all()
    return [{"id": row.id, "name": row.name, "borough": row.borough, "ons_code": row.ons_code, "categories": row.categories, "has_boundary": row.boundary is not None} for row in rows]


@app.post("/auth/signup", response_model=schemas.TokenResponse, status_code=201, tags=["users"])
def signup(payload: schemas.UserSignup, db: Session = Depends(get_db)):
    user = models.User(username=payload.username, email=payload.email.lower(), password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username or email already exists")
    return schemas.TokenResponse(access_token=create_token(user.id))


@app.post("/auth/token", response_model=schemas.TokenResponse, tags=["users"])
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(models.User).where(models.User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return schemas.TokenResponse(access_token=create_token(user.id))


@app.get("/users/me", response_model=schemas.PublicProfile, tags=["users"])
def me(user: models.User = Depends(get_current_user)):
    return user


@app.get("/profiles/{username}", response_model=schemas.PublicProfile, tags=["users"])
def profile(username: str, db: Session = Depends(get_db)):
    user = db.scalar(select(models.User).where(models.User.username == username))
    if user is None:
        raise HTTPException(404, "User not found")
    return user


@app.get("/leaderboard", response_model=list[schemas.PublicProfile], tags=["users"])
def leaderboard(limit: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)):
    return db.scalars(select(models.User).order_by(models.User.reputation.desc(), models.User.contributions.desc()).limit(limit)).all()


def task_kind_for(incident: models.Incident) -> ValidationKind:
    if incident.status == IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value:
        return ValidationKind.RESOLUTION
    return ValidationKind.DETECTION


def check_in_result(incident: models.Incident, payload: schemas.CheckInCreate) -> schemas.CheckInResponse:
    if payload.location_mode == "SIMULATION" and not settings.demo_mode:
        raise HTTPException(403, "Simulation check-in is disabled")
    distance = distance_meters(payload.latitude, payload.longitude, incident.latitude, incident.longitude)
    allowed = settings.onsite_radius_m + min(payload.location_accuracy_m, 50.0)
    return schemas.CheckInResponse(
        incident_id=incident.id,
        onsite=distance <= allowed,
        distance_m=round(distance, 1),
        allowed_radius_m=round(allowed, 1),
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_mode=payload.location_mode,
    )


@app.post("/incidents/{incident_id}/check-in", response_model=schemas.CheckInResponse, tags=["validation"])
def check_in(
    incident_id: int,
    payload: schemas.CheckInCreate,
    _: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = db.get(models.Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return check_in_result(incident, payload)


@app.get("/validation/next", response_model=schemas.IncidentResponse | None, tags=["validation"])
def next_validation(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    statuses = [IncidentStatus.AWAITING_VALIDATION.value, IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value]
    candidates = db.scalars(select(models.Incident).where(models.Incident.status.in_(statuses)).order_by(models.Incident.created_at)).all()
    prefer_gold = user.contributions % 10 == 9
    candidates.sort(key=lambda item: item.is_gold_sample != prefer_gold)
    for incident in candidates:
        kind = task_kind_for(incident)
        exists = db.scalar(select(models.Validation.id).where(
            models.Validation.incident_id == incident.id,
            models.Validation.user_id == user.id,
            models.Validation.kind == kind.value,
        ))
        if not exists:
            return incident_response(db, incident)
    return None


@app.post("/incidents/{incident_id}/validations", response_model=schemas.ValidationResponse, status_code=201, tags=["validation"])
def validate_incident(
    incident_id: int,
    payload: schemas.ValidationCreate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = db.get(models.Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    if incident.status not in {IncidentStatus.AWAITING_VALIDATION.value, IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value}:
        raise HTTPException(409, f"Incident cannot be validated in status {incident.status}")
    kind = task_kind_for(incident)
    location_result = None
    if payload.latitude is not None and payload.longitude is not None:
        location_result = check_in_result(incident, schemas.CheckInCreate(
            latitude=payload.latitude,
            longitude=payload.longitude,
            location_accuracy_m=payload.location_accuracy_m or 20,
            location_mode=payload.location_mode or "DEVICE",
        ))
    validation = models.Validation(
        incident_id=incident.id,
        user_id=user.id,
        kind=kind.value,
        answer=payload.answer,
        trust_weight=user.trust_weight,
        reward_gem=5,
        is_gold=incident.is_gold_sample,
        known_answer=incident.gold_answer,
        response_ms=payload.response_ms,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_accuracy_m=payload.location_accuracy_m,
        distance_to_incident_m=location_result.distance_m if location_result else None,
        location_mode=payload.location_mode,
        is_onsite=location_result.onsite if location_result else False,
    )
    db.add(validation)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "User has already answered this question")
    award_validation(db, user, validation)
    if not incident.is_gold_sample:
        apply_consensus(db, incident, kind)
    db.commit()
    db.refresh(validation)
    response = schemas.ValidationResponse.model_validate(validation)
    response.incident_status = incident.status
    response.gem_balance = user.gem_balance
    return response


@app.post("/incidents/{incident_id}/gold", tags=["validation"])
def mark_gold(incident_id: int, known_answer: bool, db: Session = Depends(get_db)):
    incident = db.get(models.Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    incident.is_gold_sample = True
    incident.gold_answer = known_answer
    db.commit()
    return {"incident_id": incident.id, "is_gold": True, "known_answer": known_answer}


@app.get("/rewards", response_model=list[schemas.RewardResponse], tags=["rewards"])
def rewards(db: Session = Depends(get_db)):
    return db.scalars(select(models.Reward).where(models.Reward.active.is_(True)).order_by(models.Reward.cost_gem)).all()


@app.post("/rewards/{reward_id}/redeem", response_model=schemas.RedemptionResponse, tags=["rewards"])
def redeem(reward_id: int, user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    reward = db.get(models.Reward, reward_id)
    if reward is None or not reward.active or reward.stock <= 0:
        raise HTTPException(404, "Reward is unavailable")
    if user.gem_balance < reward.cost_gem:
        raise HTTPException(409, "Not enough GEM")
    user.gem_balance -= reward.cost_gem
    reward.stock -= 1
    record = models.Redemption(
        user_id=user.id,
        reward_id=reward.id,
        cost_gem=reward.cost_gem,
        redemption_code=secrets.token_hex(8).upper(),
    )
    db.add(record)
    db.flush()
    db.add(models.GemTransaction(user_id=user.id, amount=-reward.cost_gem, reason=f"Redeemed {reward.name}"))
    if settings.reward_webhook_url:
        headers = {"Authorization": f"Bearer {settings.reward_webhook_key}"} if settings.reward_webhook_key else {}
        try:
            response = httpx.post(settings.reward_webhook_url, json={
                "redemption_id": record.id,
                "reward": reward.name,
                "partner": reward.partner,
                "redemption_code": record.redemption_code,
            }, headers=headers, timeout=20)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            db.rollback()
            raise HTTPException(502, f"Reward partner integration failed: {exc}")
    db.commit()
    db.refresh(record)
    return record


@app.post("/incidents/{incident_id}/report", response_model=schemas.ReportResponse, tags=["reporting"])
def draft_report(incident_id: int, db: Session = Depends(get_db)):
    incident = db.get(models.Incident, incident_id)
    if incident is None:
        raise HTTPException(404, "Incident not found")
    if incident.status != IncidentStatus.VERIFIED.value:
        raise HTTPException(409, "Only verified incidents can be reported")
    report = create_report(db, incident)
    db.commit()
    db.refresh(report)
    return report


@app.post("/reports/{report_id}/submit", response_model=schemas.ReportResponse, tags=["reporting"])
def confirm_report(report_id: int, db: Session = Depends(get_db)):
    report = db.get(models.Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    incident = db.get(models.Incident, report.incident_id)
    try:
        submit_report(db, incident, report)
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(502, f"Reporting integration failed: {exc}")
    db.commit()
    db.refresh(report)
    return report


@app.post("/reports/{report_id}/acknowledge", tags=["reporting"])
def acknowledge_report(report_id: int, db: Session = Depends(get_db)):
    report = db.get(models.Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    incident = db.get(models.Incident, report.incident_id)
    report.status = "ACKNOWLEDGED"
    incident.status = IncidentStatus.ACKNOWLEDGED.value
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.ACKNOWLEDGED.value))
    db.commit()
    return {"report_id": report.id, "incident_status": incident.status}


@app.post("/reports/{report_id}/claim-resolved", tags=["reporting"])
def claim_resolved(report_id: int, db: Session = Depends(get_db)):
    report = db.get(models.Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    incident = db.get(models.Incident, report.incident_id)
    incident.status = IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value
    report.status = "CLAIMED_RESOLVED"
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.CLAIMED_RESOLVED.value))
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value))
    db.commit()
    return {"report_id": report.id, "incident_status": incident.status, "question": "Is this problem still here?"}


@app.post("/audit/anchor", response_model=schemas.AuditBatchResponse | None, tags=["audit"])
def anchor_verified_incidents(db: Session = Depends(get_db)):
    batch = create_audit_batch(db)
    db.commit()
    if batch:
        db.refresh(batch)
    return batch


@app.get("/audit/incidents/{incident_id}/proof", tags=["audit"])
def incident_proof(incident_id: int, db: Session = Depends(get_db)):
    proof = proof_for_incident(db, incident_id)
    if proof is None:
        raise HTTPException(404, "Incident has not been anchored")
    return proof


@app.post("/audit/reputation-checkpoint", tags=["audit"])
def reputation_checkpoint(db: Session = Depends(get_db)):
    epoch = int(datetime.now(timezone.utc).timestamp() // (7 * 86_400))
    created = []
    for user in db.scalars(select(models.User)).all():
        payload = {"user_id": user.id, "reputation": user.reputation, "contributions": user.contributions, "epoch": epoch}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        exists = db.scalar(select(models.ReputationCheckpoint).where(
            models.ReputationCheckpoint.user_id == user.id, models.ReputationCheckpoint.epoch == epoch
        ))
        if not exists:
            db.add(models.ReputationCheckpoint(**payload, checkpoint_hash=digest))
            created.append({**payload, "checkpoint_hash": digest})
    db.commit()
    return created


def demo_image(sequence: int) -> bytes:
    image = Image.new("RGB", (1200, 675), "#d9ddd8")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 250, 1200, 675), fill="#55595c")
    draw.rectangle((0, 220, 1200, 295), fill="#adb3a9")
    draw.line((0, 525, 1200, 390), fill="#f7f2d5", width=14)
    offset = sequence * 3
    draw.ellipse((690 + offset, 375, 810 + offset, 475), fill="#151719")
    draw.polygon(((735 + offset, 385), (755 + offset, 345), (775 + offset, 385)), fill="#151719")
    draw.ellipse((820 + offset, 405, 910 + offset, 475), fill="#26292b")
    draw.rectangle((680 + offset, 350, 925 + offset, 490), outline="#ff4d4f", width=5)
    draw.text((40, 45), f"Demo street frame {sequence}", fill="#202325")
    output = BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def ensure_demo_user(db: Session, index: int) -> models.User:
    email = f"validator{index}@demo.local"
    user = db.scalar(select(models.User).where(models.User.email == email))
    if user is None:
        user = models.User(
            username=f"validator_{index}", email=email, password_hash=hash_password("demo-password"),
            reputation=850 + index * 20, trust_weight=1.0 + index * 0.1, accuracy=0.95,
        )
        db.add(user)
        db.flush()
    return user


def ensure_rewards(db: Session) -> None:
    if db.scalar(select(func.count(models.Reward.id))) == 0:
        for name, cost, partner in [
            ("Coffee", 500, "Demo Café"), ("Bike ride", 750, "Demo Mobility"),
            ("Cinema ticket", 2000, "Demo Cinema"), ("Partner event", 4500, "City Partner"),
        ]:
            db.add(models.Reward(name=name, description=f"Demo reward: {name}", cost_gem=cost, partner=partner))


@app.post("/demo/bootstrap", response_model=schemas.DemoResponse, tags=["demo"])
def bootstrap_demo(db: Session = Depends(get_db)):
    camera = models.Camera(
        name=f"Demo Street Camera {secrets.token_hex(2)}", source="demo", source_url=None,
        latitude=51.5074, longitude=-0.1278, heading=135, horizontal_fov=90,
    )
    db.add(camera)
    db.flush()
    now = datetime.now(timezone.utc)
    frames = []
    observations = []
    provider = DemoVisionProvider()
    request = schemas.DetectionRequest(detected=True, confidence=0.88, bbox=[0.56, 0.58, 0.78, 0.91])
    for sequence in range(3):
        frame = frame_from_bytes(
            db, camera, demo_image(sequence), captured_at=now - timedelta(minutes=6 - sequence * 3),
            metadata={"demo": True, "sequence": sequence},
        )
        detection = provider.analyze(request)
        observation = models.Observation(
            frame_id=frame.id, detected=detection.detected, category=detection.category,
            subcategory=detection.subcategory, confidence=detection.confidence, bbox=detection.bbox,
            provider=detection.provider, model_name=detection.model_name, raw_output=detection.raw_output,
            created_at=frame.captured_at,
        )
        db.add(observation)
        db.flush()
        attach_or_create_incident(db, observation)
        frames.append(frame)
        observations.append(observation)
    incident = observations[-1].incident_id and db.get(models.Incident, observations[-1].incident_id)
    if incident is None:
        raise HTTPException(500, "Demo temporal grouping did not produce an incident")
    users = [ensure_demo_user(db, index) for index in range(1, 4)]
    ensure_rewards(db)
    db.commit()
    return schemas.DemoResponse(
        camera_id=camera.id,
        frame_ids=[item.id for item in frames],
        observation_ids=[item.id for item in observations],
        incident_id=incident.id,
        validator_tokens=[create_token(user.id) for user in users],
        status=incident.status,
    )


@app.post("/demo/run-e2e", tags=["demo"])
def run_demo_e2e(db: Session = Depends(get_db)):
    seed = bootstrap_demo(db)
    incident = db.get(models.Incident, seed.incident_id)
    users = [db.scalar(select(models.User).where(models.User.email == f"validator{index}@demo.local")) for index in range(1, 4)]
    for user in users:
        vote = models.Validation(
            incident_id=incident.id, user_id=user.id, kind=ValidationKind.DETECTION.value,
            answer=True, trust_weight=user.trust_weight, reward_gem=5,
        )
        db.add(vote)
        db.flush()
        award_validation(db, user, vote)
        apply_consensus(db, incident, ValidationKind.DETECTION)
    report = create_report(db, incident)
    db.flush()
    submit_report(db, incident, report)
    report.status = "ACKNOWLEDGED"
    incident.status = IncidentStatus.ACKNOWLEDGED.value
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.ACKNOWLEDGED.value))
    db.flush()
    batch = create_audit_batch(db)
    incident.status = IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value
    report.status = "CLAIMED_RESOLVED"
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.CLAIMED_RESOLVED.value))
    db.add(models.IncidentStatusHistory(incident_id=incident.id, status=IncidentStatus.AWAITING_RESOLUTION_VALIDATION.value))
    for user in users:
        vote = models.Validation(
            incident_id=incident.id, user_id=user.id, kind=ValidationKind.RESOLUTION.value,
            answer=False, trust_weight=user.trust_weight, reward_gem=5,
        )
        db.add(vote)
        db.flush()
        award_validation(db, user, vote)
        apply_consensus(db, incident, ValidationKind.RESOLUTION)
    db.commit()
    return {
        "incident_id": incident.id,
        "final_status": incident.status,
        "report_reference": report.external_reference,
        "audit_batch_id": batch.id if batch else None,
        "merkle_root": batch.merkle_root if batch else None,
        "history": [item.status for item in db.scalars(select(models.IncidentStatusHistory).where(
            models.IncidentStatusHistory.incident_id == incident.id
        ).order_by(models.IncidentStatusHistory.id)).all()],
    }
