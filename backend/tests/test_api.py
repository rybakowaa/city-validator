from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def jpeg_fixture() -> bytes:
    output = BytesIO()
    Image.new("RGB", (640, 360), "#777777").save(output, format="JPEG")
    return output.getvalue()


def test_camera_and_full_lifecycle():
    with TestClient(app) as client:
        name = f"Test Camera {uuid4().hex[:8]}"
        created = client.post("/cameras", json={
            "name": name,
            "source": "test",
            "source_url": None,
            "latitude": 51.5074,
            "longitude": -0.1278,
            "heading": 135,
            "horizontal_fov": 90,
        })
        assert created.status_code == 201
        assert name in {item["name"] for item in client.get("/cameras").json()}

        result = client.post("/demo/run-e2e")
        assert result.status_code == 200, result.text
        payload = result.json()
        assert payload["final_status"] == "RESOLVED"
        assert payload["history"][-1] == "RESOLVED"
        assert payload["merkle_root"]
        proof = client.get(f"/audit/incidents/{payload['incident_id']}/proof")
        assert proof.status_code == 200
        assert proof.json()["root"] == payload["merkle_root"]


def test_photo_scan_returns_ai_bbox_and_map_area():
    with TestClient(app) as client:
        camera = client.post("/cameras", json={
            "name": f"Scan Camera {uuid4().hex[:8]}",
            "source": "upload",
            "source_url": None,
            "latitude": 51.5074,
            "longitude": -0.1278,
            "heading": 135,
            "horizontal_fov": 90,
        }).json()
        results = []
        for sequence in range(3):
            response = client.post(
                f"/cameras/{camera['id']}/scan",
                files={"image": (f"frame-{sequence}.jpg", jpeg_fixture(), "image/jpeg")},
            )
            assert response.status_code == 201, response.text
            results.append(response.json())

        assert results[0]["observation"]["provider"] == "demo"
        assert results[0]["observation"]["bbox"] == [0.56, 0.58, 0.78, 0.91]
        assert results[0]["suggested_area"]["geometry"]["type"] == "Polygon"
        assert results[0]["incident_id"] is None
        assert results[2]["incident_id"] is not None

        incident = client.get(f"/incidents/{results[2]['incident_id']}").json()
        assert incident["ai_bbox"] == [0.56, 0.58, 0.78, 0.91]
        assert incident["area"]["type"] == "Polygon"
        assert incident["evidence_width"] == 640
        assert incident["evidence_height"] == 360


def test_prediction_zones_and_onsite_gem_reward():
    with TestClient(app) as client:
        zones = client.get("/predictions/zones")
        assert zones.status_code == 200
        payload = zones.json()
        assert {item["risk_level"] for item in payload} == {"RED", "YELLOW", "GREEN"}
        assert all(item["area"]["type"] == "Polygon" for item in payload)
        assert payload[0]["recommended_visits"] == 3

        demo = client.post("/demo/bootstrap").json()
        incident = client.get(f"/incidents/{demo['incident_id']}").json()
        headers = {"Authorization": f"Bearer {demo['validator_tokens'][0]}"}
        location = {
            "latitude": incident["latitude"],
            "longitude": incident["longitude"],
            "location_accuracy_m": 5,
            "location_mode": "SIMULATION",
        }
        check_in = client.post(f"/incidents/{incident['id']}/check-in", json=location, headers=headers)
        assert check_in.status_code == 200
        assert check_in.json()["onsite"] is True

        validation = client.post(
            f"/incidents/{incident['id']}/validations",
            json={"answer": True, **location},
            headers=headers,
        )
        assert validation.status_code == 201, validation.text
        assert validation.json()["is_onsite"] is True
        assert validation.json()["reward_gem"] == 5
        assert validation.json()["gem_balance"] >= 5
