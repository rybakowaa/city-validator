from app.services.calibration import calculate_homography, project
from app.services.geolocation import estimate_area
from app.services.prediction import ZONES, circle_polygon, classify_risk, road_path_polygon
from app.services.proofs import merkle_levels
from app.services.vision import OllamaVisionProvider, WebhookVisionProvider
from app.models import Camera
from app.config import settings
from app.schemas import DetectionRequest
from app.security import create_token, decode_token, hash_password, verify_password


def test_passwords_and_tokens():
    encoded = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong", encoded)
    assert decode_token(create_token(42)) == 42


def test_geolocation_polygon_is_closed():
    camera = Camera(name="Test", source="test", latitude=51.5074, longitude=-0.1278, heading=135, horizontal_fov=90)
    area = estimate_area(camera, [0.5, 0.5, 0.75, 0.9])
    ring = area["geojson"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert 0 < area["uncertainty_m"] < 100


def test_calibration_homography():
    points = [
        {"pixel": [0, 0], "location": [-0.13, 51.51]},
        {"pixel": [1, 0], "location": [-0.12, 51.51]},
        {"pixel": [1, 1], "location": [-0.12, 51.50]},
        {"pixel": [0, 1], "location": [-0.13, 51.50]},
    ]
    homography = calculate_homography(points)
    latitude, longitude = project(homography, 0.5, 0.5)
    assert abs(latitude - 51.505) < 1e-6
    assert abs(longitude - -0.125) < 1e-6


def test_merkle_tree_is_deterministic():
    leaves = ["00" * 32, "11" * 32, "22" * 32]
    assert merkle_levels(leaves)[-1] == merkle_levels(leaves)[-1]
    assert len(merkle_levels(leaves)[-1][0]) == 64


class StubResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_webhook_vision_adapter(monkeypatch):
    monkeypatch.setattr(settings, "vision_webhook_url", "https://vision.example.test/analyze")
    monkeypatch.setattr("app.services.vision.httpx.post", lambda *args, **kwargs: StubResponse({
        "detected": True,
        "category": "WASTE",
        "subcategory": "LITTER",
        "confidence": 0.91,
        "bbox": [0.1, 0.2, 0.3, 0.4],
        "model": "test-vlm",
    }))
    result = WebhookVisionProvider().analyze(DetectionRequest(), image_url="https://evidence.example.test/frame.jpg")
    assert result.detected is True
    assert result.model_name == "test-vlm"


def test_ollama_vision_adapter_sanitises_output(monkeypatch):
    monkeypatch.setattr("app.services.vision.httpx.post", lambda *args, **kwargs: StubResponse({
        "message": {"content": '{"detected":true,"category":"WASTE","subcategory":"UNKNOWN","confidence":1.4,"bbox":[1,0,0,2]}'},
        "eval_count": 12,
    }))
    result = OllamaVisionProvider().analyze(DetectionRequest(), image_bytes=b"jpeg")
    assert result.detected is True
    assert result.subcategory == "LITTER"
    assert result.confidence == 1.0
    assert result.bbox == [0.45, 0.45, 0.55, 0.55]


def test_ollama_vision_adapter_accepts_road_incident(monkeypatch):
    monkeypatch.setattr("app.services.vision.httpx.post", lambda *args, **kwargs: StubResponse({
        "message": {"content": '{"detected":true,"category":"ROADS","subcategory":"POTHOLE","confidence":0.93,"bbox":[0.3,0.5,0.7,0.9]}'},
        "eval_count": 14,
    }))
    result = OllamaVisionProvider().analyze(DetectionRequest(), image_bytes=b"jpeg")
    assert result.detected is True
    assert result.category == "ROADS"
    assert result.subcategory == "POTHOLE"
    assert result.bbox == [0.3, 0.5, 0.7, 0.9]


def test_detection_request_validates_category_pair():
    request = DetectionRequest(category="roads", subcategory="pothole")
    assert request.category == "ROADS"
    assert request.subcategory == "POTHOLE"


def test_prediction_risk_bands():
    assert classify_risk(0.82) == "RED"
    assert classify_risk(0.55) == "YELLOW"
    assert classify_risk(0.19) == "GREEN"


def test_borough_market_prediction_follows_road_path():
    zone = next(item for item in ZONES if item.id == "borough-market-bin-watch")
    area = road_path_polygon(zone.path, zone.width_m)
    ring = area["coordinates"][0]
    assert zone.shape == "ROAD_PATH"
    assert ring[0] == ring[-1]
    assert len(ring) == len(zone.path) * 2 + 1
    assert min(point[0] for point in ring) < -0.092
    assert max(point[1] for point in ring) > 51.5058


def test_trafalgar_prediction_uses_street_perimeter_not_square_area():
    zone = next(item for item in ZONES if item.id == "trafalgar-square-litter")
    area = road_path_polygon(zone.path, zone.width_m)
    ring = area["coordinates"][0]
    assert zone.shape == "ROAD_PATH"
    assert ring[0] == ring[-1]
    assert len(ring) == len(zone.path) * 2 + 1
    assert min(point[0] for point in ring) < -0.129
    assert max(point[0] for point in ring) > -0.1274


def test_live_camera_locations_have_prediction_road_paths():
    expected = {
        "deptford-graffiti-recurrence",
        "denmark-hill-pavement-watch",
        "ladywell-graffiti-recurrence",
    }
    zones = {item.id: item for item in ZONES if item.id in expected}
    assert set(zones) == expected
    for zone in zones.values():
        area = road_path_polygon(zone.path, zone.width_m)
        assert zone.shape == "ROAD_PATH"
        assert area["coordinates"][0][0] == area["coordinates"][0][-1]


def test_paddington_predictions_follow_named_streets():
    expected = {
        "sussex-dumping-hotspot",
        "sussex-kerb-watch",
        "paddington-low-waste",
    }
    zones = {item.id: item for item in ZONES if item.id in expected}
    assert set(zones) == expected
    for zone in zones.values():
        area = road_path_polygon(zone.path, zone.width_m)
        ring = area["coordinates"][0]
        assert zone.shape == "ROAD_PATH"
        assert len(zone.path) >= 9
        assert ring[0] == ring[-1]


def test_analogue_zones_are_explicit_camera_coverage_gaps():
    expected = {
        "maltby-market-analogue": ("borough-market-bin-watch", 0.86),
        "spitalfields-market-analogue": ("borough-market-bin-watch", 0.82),
        "seven-dials-analogue": ("trafalgar-square-litter", 0.79),
    }
    zones = {item.id: item for item in ZONES if item.id in expected}
    assert set(zones) == set(expected)
    for zone_id, zone in zones.items():
        area = circle_polygon(zone.latitude, zone.longitude, zone.radius_m, uneven=False)
        analogue_zone_id, similarity_score = expected[zone_id]
        assert zone.shape == "ANALOGUE_AREA"
        assert zone.inference_type == "ANALOGUE"
        assert zone.analogue_zone_id == analogue_zone_id
        assert zone.analogue_name
        assert zone.coverage_status == "NO_CONNECTED_CAMERA"
        assert zone.similarity_score == similarity_score
        assert area["coordinates"][0][0] == area["coordinates"][0][-1]
