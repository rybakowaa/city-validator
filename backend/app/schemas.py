from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .domain import INCIDENT_TAXONOMY


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CameraCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    source: str = Field(min_length=2, max_length=100)
    source_url: str | None = Field(default=None, max_length=1000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    heading: float = Field(ge=0, lt=360)
    horizontal_fov: float = Field(gt=0, le=180)
    detection_roi: list[float] | None = None
    detection_roi_category: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def validate_detection_roi(self):
        if self.detection_roi is not None:
            bbox = self.detection_roi
            if len(bbox) != 4 or any(point < 0 or point > 1 for point in bbox) or bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
                raise ValueError("detection_roi must be [x1,y1,x2,y2] normalized to 0..1")
        if self.detection_roi_category is not None:
            self.detection_roi_category = self.detection_roi_category.strip().upper()
            if self.detection_roi_category not in INCIDENT_TAXONOMY:
                raise ValueError(f"detection_roi_category must be one of {sorted(INCIDENT_TAXONOMY)}")
        return self


class CameraResponse(CameraCreate, ORMModel):
    id: int
    active: bool


class FrameCreate(BaseModel):
    image_url: str
    captured_at: datetime | None = None
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class FrameResponse(ORMModel):
    id: int
    camera_id: int
    captured_at: datetime
    image_url: str
    content_sha256: str
    width: int | None
    height: int | None


class DetectionRequest(BaseModel):
    detected: bool | None = None
    category: str = "WASTE"
    subcategory: str = "ILLEGAL_DUMPING"
    confidence: float | None = Field(default=None, ge=0, le=1)
    bbox: list[float] | None = None

    @field_validator("category", "subcategory", mode="before")
    @classmethod
    def normalise_taxonomy_value(cls, value: str) -> str:
        return str(value).strip().upper()

    @model_validator(mode="after")
    def validate_taxonomy(self):
        if self.category not in INCIDENT_TAXONOMY:
            raise ValueError(f"supported categories: {sorted(INCIDENT_TAXONOMY)}")
        if self.subcategory not in INCIDENT_TAXONOMY[self.category]:
            raise ValueError(
                f"supported {self.category} subcategories: {list(INCIDENT_TAXONOMY[self.category])}"
            )
        return self

    @field_validator("bbox")
    @classmethod
    def validate_bbox(cls, value: list[float] | None) -> list[float] | None:
        if value is None:
            return value
        if len(value) != 4 or any(point < 0 or point > 1 for point in value):
            raise ValueError("bbox must be four normalized values between 0 and 1")
        if value[0] >= value[2] or value[1] >= value[3]:
            raise ValueError("bbox must follow [x1, y1, x2, y2]")
        return value


class ObservationResponse(ORMModel):
    id: int
    frame_id: int
    incident_id: int | None
    detected: bool
    category: str
    subcategory: str
    confidence: float
    bbox: list[float]
    provider: str
    model_name: str
    created_at: datetime


class IncidentResponse(BaseModel):
    id: int
    camera_id: int
    camera_name: str
    camera_source: str
    camera_latitude: float
    camera_longitude: float
    camera_heading: float
    camera_fov: float
    category: str
    subcategory: str
    title: str
    status: str
    confidence: float
    latitude: float
    longitude: float
    estimated_bearing: float
    location_uncertainty_m: float
    area: dict[str, Any]
    evidence_frame_id: int
    evidence_image_url: str
    evidence_width: int | None
    evidence_height: int | None
    ai_bbox: list[float] | None
    ai_provider: str | None
    ai_model: str | None
    first_detected_at: datetime
    last_observed_at: datetime
    verified_at: datetime | None
    resolved_at: datetime | None
    incident_hash: str | None
    votes_yes: float = 0
    votes_no: float = 0


class ScanAreaResponse(BaseModel):
    latitude: float
    longitude: float
    bearing: float
    uncertainty_m: float
    geometry: dict[str, Any]


class PhotoScanResponse(BaseModel):
    frame: FrameResponse
    observation: ObservationResponse
    suggested_area: ScanAreaResponse | None
    incident_id: int | None


class UserSignup(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,30}$")
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PublicProfile(ORMModel):
    id: int
    username: str
    reputation: int
    contributions: int
    accuracy: float
    level: int
    gem_balance: int


class ValidationCreate(BaseModel):
    answer: bool
    response_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_accuracy_m: float | None = Field(default=None, ge=0, le=10_000)
    location_mode: Literal["DEVICE", "SIMULATION"] | None = None

    @model_validator(mode="after")
    def validate_location_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        if self.location_mode and self.latitude is None:
            raise ValueError("location_mode requires latitude and longitude")
        return self


class ValidationResponse(ORMModel):
    id: int
    incident_id: int
    user_id: int
    kind: str
    answer: bool
    reward_gem: int
    created_at: datetime
    incident_status: str | None = None
    gem_balance: int | None = None
    is_onsite: bool = False
    distance_to_incident_m: float | None = None


class CheckInCreate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    location_accuracy_m: float = Field(default=20, ge=0, le=10_000)
    location_mode: Literal["DEVICE", "SIMULATION"] = "DEVICE"


class CheckInResponse(BaseModel):
    incident_id: int
    onsite: bool
    distance_m: float
    allowed_radius_m: float
    latitude: float
    longitude: float
    location_mode: str


class RiskZoneResponse(BaseModel):
    id: str
    name: str
    borough: str
    category: str
    subcategory: str
    probability: float
    risk_level: str
    latitude: float
    longitude: float
    shape: str = "AREA"
    inference_type: str = "HISTORY"
    analogue_zone_id: str | None = None
    analogue_name: str | None = None
    similarity_score: float | None = None
    coverage_status: str = "CAMERA_COVERED"
    activity_signal: str | None = None
    area: dict[str, Any]
    horizon: str
    peak_window: str
    baseline_visits: int
    recommended_visits: int
    recommendation: str
    explanation: list[str]
    supporting_incidents: int
    simulation: bool = True


class EvaluationLabelCreate(BaseModel):
    waste_present: bool
    subcategory: str | None = None
    bbox: list[float] | None = None


class EvaluationMetrics(BaseModel):
    total: int
    precision: float
    recall: float
    true_positive: int
    false_positive: int
    false_negative: int


class RewardResponse(ORMModel):
    id: int
    name: str
    description: str
    cost_gem: int
    partner: str
    stock: int


class RedemptionResponse(ORMModel):
    id: int
    reward_id: int
    cost_gem: int
    status: str
    redemption_code: str
    created_at: datetime


class ReportResponse(ORMModel):
    id: int
    incident_id: int
    authority_id: int
    status: str
    payload: dict
    external_reference: str | None
    submitted_at: datetime | None


class AuditBatchResponse(ORMModel):
    id: int
    merkle_root: str
    chain: str
    transaction_hash: str | None
    anchored_at: datetime


class DemoResponse(BaseModel):
    camera_id: int
    frame_ids: list[int]
    observation_ids: list[int]
    incident_id: int
    validator_tokens: list[str]
    status: str
