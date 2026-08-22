from datetime import datetime, timezone

from geoalchemy2 import Geometry
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Camera(Base):
    __tablename__ = "cameras"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    heading: Mapped[float] = mapped_column(Float, nullable=False)
    horizontal_fov: Mapped[float] = mapped_column(Float, nullable=False)
    detection_roi: Mapped[list | None] = mapped_column(JSON, nullable=True)
    detection_roi_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CameraCalibration(Base):
    __tablename__ = "camera_calibrations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), unique=True, index=True)
    control_points: Mapped[list] = mapped_column(JSON, default=list)
    homography: Mapped[list | None] = mapped_column(JSON, nullable=True)
    calibrated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Frame(Base):
    __tablename__ = "frames"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    image_url: Mapped[str] = mapped_column(String(2000))
    storage_key: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    camera: Mapped[Camera] = relationship()


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    category: Mapped[str] = mapped_column(String(50), index=True)
    subcategory: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(80), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    estimated_bearing: Mapped[float] = mapped_column(Float)
    location_uncertainty_m: Mapped[float] = mapped_column(Float)
    area: Mapped[object] = mapped_column(Geometry("POLYGON", srid=4326), nullable=False)
    area_geojson: Mapped[dict] = mapped_column(JSON)
    evidence_frame_id: Mapped[int] = mapped_column(ForeignKey("frames.id"))
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    incident_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    is_gold_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    gold_answer: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    camera: Mapped[Camera] = relationship()
    evidence_frame: Mapped[Frame] = relationship(foreign_keys=[evidence_frame_id])


class Observation(Base):
    __tablename__ = "observations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    frame_id: Mapped[int] = mapped_column(ForeignKey("frames.id"), unique=True, index=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True, index=True)
    detected: Mapped[bool] = mapped_column(Boolean)
    category: Mapped[str] = mapped_column(String(50), index=True)
    subcategory: Mapped[str] = mapped_column(String(100), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    bbox: Mapped[list] = mapped_column(JSON)
    provider: Mapped[str] = mapped_column(String(100))
    model_name: Mapped[str] = mapped_column(String(100))
    raw_output: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    frame: Mapped[Frame] = relationship()


class EvaluationLabel(Base):
    __tablename__ = "evaluation_labels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    frame_id: Mapped[int] = mapped_column(ForeignKey("frames.id"), unique=True)
    waste_present: Mapped[bool] = mapped_column(Boolean)
    subcategory: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bbox: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(500))
    reputation: Mapped[int] = mapped_column(Integer, default=500)
    contributions: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    level: Mapped[int] = mapped_column(Integer, default=1)
    gem_balance: Mapped[int] = mapped_column(Integer, default=0)
    trust_weight: Mapped[float] = mapped_column(Float, default=0.3)
    fraud_probability: Mapped[float] = mapped_column(Float, default=0.0)
    category_accuracy: Mapped[dict] = mapped_column(JSON, default=dict)
    gold_correct: Mapped[int] = mapped_column(Integer, default=0)
    gold_total: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Validation(Base):
    __tablename__ = "validations"
    __table_args__ = (UniqueConstraint("incident_id", "user_id", "kind", name="uq_validation_vote"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    answer: Mapped[bool] = mapped_column(Boolean)
    trust_weight: Mapped[float] = mapped_column(Float)
    reward_gem: Mapped[int] = mapped_column(Integer, default=5)
    is_gold: Mapped[bool] = mapped_column(Boolean, default=False)
    known_answer: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_to_incident_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_mode: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_onsite: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IncidentStatusHistory(Base):
    __tablename__ = "incident_status_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    status: Mapped[str] = mapped_column(String(80))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GemTransaction(Base):
    __tablename__ = "gem_transactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(255))
    validation_id: Mapped[int | None] = mapped_column(ForeignKey("validations.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Reward(Base):
    __tablename__ = "rewards"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    cost_gem: Mapped[int] = mapped_column(Integer)
    partner: Mapped[str] = mapped_column(String(255))
    stock: Mapped[int] = mapped_column(Integer, default=100)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Redemption(Base):
    __tablename__ = "redemptions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reward_id: Mapped[int] = mapped_column(ForeignKey("rewards.id"))
    cost_gem: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="ISSUED")
    redemption_code: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Authority(Base):
    __tablename__ = "authorities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    borough: Mapped[str] = mapped_column(String(100), index=True)
    ons_code: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=True)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    boundary: Mapped[object | None] = mapped_column(Geometry("GEOMETRY", srid=4326), nullable=True)
    boundary_source: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    endpoint_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), unique=True)
    authority_id: Mapped[int] = mapped_column(ForeignKey("authorities.id"))
    status: Mapped[str] = mapped_column(String(50), default="DRAFT")
    payload: Mapped[dict] = mapped_column(JSON)
    external_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditBatch(Base):
    __tablename__ = "audit_batches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    merkle_root: Mapped[str] = mapped_column(String(64), unique=True)
    chain: Mapped[str] = mapped_column(String(80), default="local")
    transaction_hash: Mapped[str | None] = mapped_column(String(100), nullable=True)
    anchored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLeaf(Base):
    __tablename__ = "audit_leaves"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("audit_batches.id"), index=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), unique=True)
    leaf_hash: Mapped[str] = mapped_column(String(64))
    leaf_index: Mapped[int] = mapped_column(Integer)


class ReputationCheckpoint(Base):
    __tablename__ = "reputation_checkpoints"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    epoch: Mapped[int] = mapped_column(Integer)
    reputation: Mapped[int] = mapped_column(Integer)
    contributions: Mapped[int] = mapped_column(Integer)
    checkpoint_hash: Mapped[str] = mapped_column(String(64))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("audit_batches.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
