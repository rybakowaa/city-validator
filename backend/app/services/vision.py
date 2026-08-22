from dataclasses import dataclass
import base64
import json
import re

import httpx

from ..config import settings
from ..domain import INCIDENT_TAXONOMY
from ..schemas import DetectionRequest


@dataclass
class Detection:
    detected: bool
    category: str
    subcategory: str
    confidence: float
    bbox: list[float]
    provider: str
    model_name: str
    raw_output: dict


def normalise_detection_taxonomy(category: object, subcategory: object, default_category: str) -> tuple[str, str]:
    """Recover a valid category pair from occasionally imperfect VLM JSON."""
    category_value = str(category or default_category).strip().upper()
    subcategory_value = str(subcategory or "").strip().upper()
    if category_value in INCIDENT_TAXONOMY and subcategory_value in INCIDENT_TAXONOMY[category_value]:
        return category_value, subcategory_value
    for candidate_category, candidate_subcategories in INCIDENT_TAXONOMY.items():
        if subcategory_value in candidate_subcategories:
            return candidate_category, subcategory_value
    if category_value not in INCIDENT_TAXONOMY:
        category_value = default_category if default_category in INCIDENT_TAXONOMY else "WASTE"
    return category_value, INCIDENT_TAXONOMY[category_value][0]


def normalise_bbox(value: object) -> list[float]:
    try:
        bbox = [float(point) for point in value]  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return [0.45, 0.45, 0.55, 0.55]
    if len(bbox) != 4 or any(point < 0 or point > 1 for point in bbox) or bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
        return [0.45, 0.45, 0.55, 0.55]
    return bbox


class DemoVisionProvider:
    """Deterministic local adapter. Replace behind this interface with a VLM in production."""

    def analyze(self, request: DetectionRequest, image_url: str | None = None, image_bytes: bytes | None = None) -> Detection:
        detected = True if request.detected is None else request.detected
        confidence = request.confidence if request.confidence is not None else (0.88 if detected else 0.08)
        bbox = request.bbox or [0.56, 0.58, 0.78, 0.91]
        return Detection(
            detected=detected,
            category=request.category,
            subcategory=request.subcategory,
            confidence=confidence,
            bbox=bbox,
            provider="demo",
            model_name="structured-demo-v1",
            raw_output={"mode": "deterministic", "schema_version": 1},
        )


class WebhookVisionProvider:
    """Provider-neutral VLM boundary accepting the documented structured detection schema."""

    def analyze(self, request: DetectionRequest, image_url: str | None = None, image_bytes: bytes | None = None) -> Detection:
        if not settings.vision_webhook_url:
            raise RuntimeError("VISION_WEBHOOK_URL is required for AI_PROVIDER=webhook")
        headers = {"Authorization": f"Bearer {settings.vision_webhook_key}"} if settings.vision_webhook_key else {}
        response = httpx.post(
            settings.vision_webhook_url,
            json={"image_url": image_url, **request.model_dump()},
            headers=headers,
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        category, subcategory = normalise_detection_taxonomy(
            payload.get("category"), payload.get("subcategory"), request.category
        )
        return Detection(
            detected=bool(payload["detected"]), category=category, subcategory=subcategory,
            confidence=max(0.0, min(1.0, float(payload["confidence"]))),
            bbox=normalise_bbox(payload.get("bbox")), provider="webhook",
            model_name=str(payload.get("model", "external-vlm")), raw_output=payload,
        )


class OllamaVisionProvider:
    def analyze(self, request: DetectionRequest, image_url: str | None = None, image_bytes: bytes | None = None) -> Detection:
        if image_bytes is None:
            if not image_url:
                raise RuntimeError("Ollama vision requires image evidence")
            response = httpx.get(image_url, timeout=30)
            response.raise_for_status()
            image_bytes = response.content
        taxonomy = json.dumps(INCIDENT_TAXONOMY, separators=(",", ":"))
        prompt = (
            "Inspect this fixed city street camera image for the single clearest actionable urban incident. "
            f"This analysis request is calibrated for the {request.category} category. Prioritise that category, "
            "but treat calibration only as a search hint: never claim an incident unless it is clearly visible. "
            "Allowed category and subcategory pairs are: " + taxonomy + ". "
            "Return exactly one JSON object with keys detected (boolean), category, subcategory, confidence "
            "(0..1), and bbox ([x1,y1,x2,y2] normalized 0..1 around the incident). Detect waste, road "
            "damage or debris, pavement/access obstructions, damaged street infrastructure, vandalism, and "
            "environmental hazards. Loose rubbish and white or black refuse bags piled on or beside a pavement "
            "are WASTE; put the bbox tightly around the bags or rubbish. OVERFLOWING_BIN requires a visible waste "
            "bin or container. Refuse bags without a visible bin are ILLEGAL_DUMPING. Inspect the whole image, "
            "including partially cropped pavement edges and all four corners. The bbox must use the object's actual "
            "coordinates and must never be a generic central box. Ordinary vehicles, pedestrians, shadows, "
            "traffic cones, legitimate construction barriers and intact street objects are not incidents. Do not "
            "classify cones or an active construction site as road debris or road damage. If none is visible use "
            "detected=false, confidence below 0.5 and bbox "
            "[0.45,0.45,0.55,0.55]. Do not use markdown or additional keys."
        )
        response = httpx.post(
            f"{settings.ollama_url.rstrip('/')}/api/chat",
            json={
                "model": settings.ollama_model,
                "stream": False,
                "format": "json",
                "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(image_bytes).decode()]}],
                "options": {"temperature": 0},
            },
            timeout=180,
        )
        response.raise_for_status()
        envelope = response.json()
        content = envelope["message"]["content"].strip()
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise RuntimeError("Ollama did not return structured JSON")
        payload = json.loads(match.group())
        bbox = normalise_bbox(payload.get("bbox"))
        category, subcategory = normalise_detection_taxonomy(
            payload.get("category"), payload.get("subcategory"), request.category
        )
        detected_value = payload.get("detected", False)
        detected = detected_value if isinstance(detected_value, bool) else str(detected_value).lower() == "true"
        confidence = max(0.0, min(1.0, float(payload.get("confidence", 0.0))))
        return Detection(
            detected=detected,
            category=category,
            subcategory=subcategory,
            confidence=confidence,
            bbox=bbox,
            provider="ollama",
            model_name=settings.ollama_model,
            raw_output={"response": payload, "eval_count": envelope.get("eval_count"), "total_duration": envelope.get("total_duration")},
        )


def get_vision_provider() -> DemoVisionProvider:
    if settings.ai_provider == "demo":
        return DemoVisionProvider()
    if settings.ai_provider == "webhook":
        return WebhookVisionProvider()  # type: ignore[return-value]
    if settings.ai_provider == "ollama":
        return OllamaVisionProvider()  # type: ignore[return-value]
    raise RuntimeError(f"AI_PROVIDER={settings.ai_provider!r} is not configured")
