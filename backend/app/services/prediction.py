from dataclasses import dataclass
from datetime import datetime, timezone
from math import atan2, cos, degrees, pi, radians, sin

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..schemas import RiskZoneResponse
from .geolocation import destination, distance_meters


@dataclass(frozen=True)
class ZoneDefinition:
    id: str
    name: str
    borough: str
    category: str
    subcategory: str
    latitude: float
    longitude: float
    radius_m: float
    base_probability: float
    peak_window: str
    pattern: str
    shape: str = "AREA"
    bearing: float = 0
    length_m: float = 0
    width_m: float = 0
    path: tuple[tuple[float, float], ...] = ()
    inference_type: str = "HISTORY"
    analogue_zone_id: str | None = None
    analogue_name: str | None = None
    similarity_score: float | None = None
    coverage_status: str = "CAMERA_COVERED"
    activity_signal: str | None = None


ZONES = (
    ZoneDefinition(
        "trafalgar-square-litter", "Trafalgar Square · perimeter street litter pressure", "Westminster", "WASTE", "LITTER",
        51.50770, -0.12810, 210, 0.81, "Today · 17:00–23:00", "Heavy visitor footfall raises repeat litter risk along the streets surrounding the square",
        "ROAD_PATH", width_m=13,
        path=(
            # OSM carriageway centreline around the west, south and east edges
            # of Trafalgar Square. The pedestrian square itself stays unfilled.
            (51.5082631, -0.1290407),
            (51.5081616, -0.1289624),
            (51.5076792, -0.1287694),
            (51.5075934, -0.1287188),
            (51.5075514, -0.1286464),
            (51.5075365, -0.1286039),
            (51.5075285, -0.1285019),
            (51.5075193, -0.1283646),
            (51.5075214, -0.1281533),
            (51.5075476, -0.1278268),
            (51.5076490, -0.1274781),
            (51.5077347, -0.1272457),
            (51.5078235, -0.1271496),
            (51.5079586, -0.1271506),
            (51.5082560, -0.1272353),
            (51.5084297, -0.1273077),
            (51.5086040, -0.1273444),
        ),
    ),
    ZoneDefinition(
        "borough-market-bin-watch", "Borough Market · Park & Stoney Street watch", "Southwark", "WASTE", "OVERFLOWING_BIN",
        51.50548, -0.09135, 190, 0.63, "Today · 15:00–20:00", "Market closing traffic increases pressure on bins along Park Street and Stoney Street",
        "ROAD_PATH", width_m=10.5,
        path=(
            # OSM road centreline from Barrafina on Park Street, turning north
            # onto Stoney Street and ending beside Paul Smith Borough Yards.
            (51.5052600, -0.0920614),
            (51.5052492, -0.0919639),
            (51.5052691, -0.0918848),
            (51.5053017, -0.0917809),
            (51.5053222, -0.0917181),
            (51.5053834, -0.0915379),
            (51.5054187, -0.0914333),
            (51.5054487, -0.0913432),
            (51.5054806, -0.0912593),
            (51.5056862, -0.0914759),
            (51.5057855, -0.0915604),
            (51.5058536, -0.0915818),
            (51.5058884, -0.0915850),
        ),
    ),
    ZoneDefinition(
        "maltby-market-analogue", "Maltby Street Market · Gemma coverage-gap check", "Southwark", "WASTE", "LITTER",
        51.4992577, -0.0756237, 115, 0.64, "Weekend close · 15:00–18:00", "Gemma found a matching food-market activity pattern despite the absence of a connected camera",
        "ANALOGUE_AREA",
        inference_type="ANALOGUE",
        analogue_zone_id="borough-market-bin-watch",
        analogue_name="Borough Market · Park & Stoney Street watch",
        similarity_score=0.86,
        coverage_status="NO_CONNECTED_CAMERA",
        activity_signal="Weekend street-food trading, a narrow visitor route, railway arches and a concentrated closing window resemble Borough Market's waste-pressure pattern",
    ),
    ZoneDefinition(
        "spitalfields-market-analogue", "Old Spitalfields Market · Gemma coverage-gap check", "Tower Hamlets", "WASTE", "OVERFLOWING_BIN",
        51.5196640, -0.0754970, 125, 0.61, "Market close · 17:00–20:00", "Gemma found a matching covered-market closing pattern without direct visual evidence from a connected camera",
        "ANALOGUE_AREA",
        inference_type="ANALOGUE",
        analogue_zone_id="borough-market-bin-watch",
        analogue_name="Borough Market · Park & Stoney Street watch",
        similarity_score=0.82,
        coverage_status="NO_CONNECTED_CAMERA",
        activity_signal="Dense food stalls, a concentrated closing window and bins along narrow pedestrian exits resemble Borough Market's overflowing-bin pattern",
    ),
    ZoneDefinition(
        "seven-dials-analogue", "Seven Dials · Gemma coverage-gap check", "Camden", "WASTE", "LITTER",
        51.5138010, -0.1275470, 110, 0.57, "Evening peak · 18:00–23:00", "Gemma found a matching visitor-footfall pattern in a camera coverage gap",
        "ANALOGUE_AREA",
        inference_type="ANALOGUE",
        analogue_zone_id="trafalgar-square-litter",
        analogue_name="Trafalgar Square · perimeter street litter pressure",
        similarity_score=0.79,
        coverage_status="NO_CONNECTED_CAMERA",
        activity_signal="Seven converging streets, high evening footfall and takeaway activity resemble Trafalgar Square's perimeter litter-pressure pattern",
    ),
    ZoneDefinition(
        "deptford-graffiti-recurrence", "Deptford Broadway · graffiti recurrence", "Lewisham", "VANDALISM", "GRAFFITI",
        51.47476, -0.02431, 180, 0.74, "Next 24–48 hours", "Repeated graffiti evidence raises recurrence risk along the Deptford Broadway frontage",
        "ROAD_PATH", width_m=10.5,
        path=(
            (51.4748004, -0.0246370),
            (51.4747655, -0.0243792),
            (51.4747551, -0.0243079),
            (51.4747476, -0.0242617),
            (51.4747409, -0.0242240),
            (51.4746964, -0.0239828),
            (51.4746617, -0.0237969),
        ),
    ),
    ZoneDefinition(
        "denmark-hill-pavement-watch", "Denmark Hill · pavement obstruction watch", "Southwark", "ACCESSIBILITY", "BLOCKED_PAVEMENT",
        51.46721, -0.09079, 170, 0.58, "Today · 14:00–21:00", "Dockless vehicle clustering can repeatedly obstruct the pavement near Champion Park",
        "ROAD_PATH", width_m=9,
        path=(
            (51.4669300, -0.0906100),
            (51.4671046, -0.0907535),
            (51.4671686, -0.0908059),
            (51.4672881, -0.0909035),
            (51.4673401, -0.0909460),
            (51.4674707, -0.0910385),
        ),
    ),
    ZoneDefinition(
        "ladywell-graffiti-recurrence", "Ladywell High Street · graffiti recurrence", "Lewisham", "VANDALISM", "GRAFFITI",
        51.45615, -0.01486, 180, 0.68, "Next 24–48 hours", "Visible frontage graffiti creates a higher repeat-vandalism risk around the Old Fire Station",
        "ROAD_PATH", width_m=10.5,
        path=(
            (51.4564179, -0.0145253),
            (51.4563266, -0.0146119),
            (51.4562678, -0.0146665),
            (51.4561195, -0.0147925),
            (51.4560298, -0.0148695),
            (51.4559698, -0.0149211),
            (51.4557937, -0.0150791),
        ),
    ),
    ZoneDefinition(
        "sussex-dumping-hotspot", "Sussex Gardens · likely dumping", "Westminster", "WASTE", "ILLEGAL_DUMPING",
        51.51586, -0.17155, 230, 0.82, "Today · 16:00–21:00", "Repeated waste evidence beside the Sussex Gardens kerb",
        "ROAD_PATH", width_m=12,
        path=(
            # OSM carriageway centreline along Sussex Gardens through the
            # camera evidence point toward the Paddington junction.
            (51.5150364, -0.1729388),
            (51.5158160, -0.1715262),
            (51.5158408, -0.1714823),
            (51.5158654, -0.1714396),
            (51.5158856, -0.1714045),
            (51.5159442, -0.1713029),
            (51.5160090, -0.1711876),
            (51.5160443, -0.1711246),
            (51.5160841, -0.1710537),
            (51.5162203, -0.1708117),
            (51.5162802, -0.1707050),
        ),
    ),
    ZoneDefinition(
        "abbey-crossing-repair", "Abbey Road crossing · repair needed", "Westminster", "ROADS", "DAMAGED_ROAD_MARKINGS",
        51.53194, -0.17722, 240, 0.76, "Next 24 hours", "Visible wear around the crossing raises repeat repair risk",
        "CORRIDOR", 344, 260, 52,
    ),
    ZoneDefinition(
        "sussex-kerb-watch", "Southwick Street · surface watch", "Westminster", "ROADS", "ROAD_DAMAGE",
        51.51642, -0.16982, 190, 0.55, "Next 24–48 hours", "Uneven kerb edge and nearby road-maintenance activity along Southwick Street",
        "ROAD_PATH", width_m=8.5,
        path=(
            # Residential carriageway from the Sussex Gardens junction.
            (51.5158598, -0.1691731),
            (51.5162197, -0.1696826),
            (51.5162928, -0.1697861),
            (51.5165236, -0.1701126),
            (51.5165732, -0.1701829),
            (51.5166461, -0.1702920),
            (51.5168978, -0.1706685),
            (51.5169059, -0.1706807),
            (51.5171110, -0.1709874),
        ),
    ),
    ZoneDefinition(
        "abbey-kerb-litter", "Abbey Road kerb · likely litter", "Westminster", "WASTE", "LITTER",
        51.53082, -0.17672, 210, 0.49, "Today · 18:00–23:00", "Visitor footfall increases the chance of litter along the kerb",
        "CORRIDOR", 342, 230, 42,
    ),
    ZoneDefinition(
        "paddington-low-waste", "Paddington · South Wharf Road low waste risk", "Westminster", "WASTE", "LITTER",
        51.51762, -0.17470, 180, 0.21, "Next 24 hours", "Low recent waste frequency and sufficient collection capacity along South Wharf Road",
        "ROAD_PATH", width_m=9,
        path=(
            # OSM centreline beside St Mary's Hospital and Paddington Station.
            (51.5172813, -0.1759979),
            (51.5173620, -0.1758601),
            (51.5174108, -0.1757763),
            (51.5174304, -0.1757208),
            (51.5174545, -0.1756383),
            (51.5174680, -0.1755827),
            (51.5174817, -0.1755155),
            (51.5175394, -0.1751809),
            (51.5177278, -0.1740616),
        ),
    ),
    ZoneDefinition(
        "maida-vale-low-repair", "Maida Vale edge · low repair risk", "Westminster", "INFRASTRUCTURE", "DAMAGED_BOLLARD",
        51.52786, -0.18108, 210, 0.18, "Next 48 hours", "Stable roadside infrastructure with no recent supporting signal",
        "CORRIDOR", 350, 240, 50,
    ),
)


def circle_polygon(latitude: float, longitude: float, radius_m: float, points: int = 28, uneven: bool = True) -> dict:
    ring = []
    for index in range(points):
        angle = index * 360 / points
        uneven_radius = radius_m * (0.88 + 0.12 * sin(index * pi / 3)) if uneven else radius_m
        lat, lon = destination(latitude, longitude, angle, uneven_radius)
        ring.append([lon, lat])
    ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def offset_point(latitude: float, longitude: float, bearing: float, along_m: float, cross_m: float) -> tuple[float, float]:
    along_bearing = bearing if along_m >= 0 else bearing + 180
    latitude, longitude = destination(latitude, longitude, along_bearing, abs(along_m))
    cross_bearing = bearing + 90 if cross_m >= 0 else bearing - 90
    return destination(latitude, longitude, cross_bearing, abs(cross_m))


def corridor_polygon(latitude: float, longitude: float, bearing: float, length_m: float, width_m: float) -> dict:
    """Make an intentionally uneven strip resembling a kerb or road edge."""
    outline = (
        (-0.54, -0.34), (-0.22, -0.52), (0.17, -0.42), (0.53, -0.31),
        (0.49, 0.39), (0.13, 0.54), (-0.19, 0.43), (-0.57, 0.27),
    )
    ring = []
    for along_fraction, cross_fraction in outline:
        point_latitude, point_longitude = offset_point(
            latitude,
            longitude,
            bearing,
            along_fraction * length_m,
            cross_fraction * width_m,
        )
        ring.append([point_longitude, point_latitude])
    ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def bearing_between(start: tuple[float, float], end: tuple[float, float]) -> float:
    latitude_1, longitude_1 = map(radians, start)
    latitude_2, longitude_2 = map(radians, end)
    delta_longitude = longitude_2 - longitude_1
    y = sin(delta_longitude) * cos(latitude_2)
    x = cos(latitude_1) * sin(latitude_2) - sin(latitude_1) * cos(latitude_2) * cos(delta_longitude)
    return degrees(atan2(y, x)) % 360


def road_path_polygon(path: tuple[tuple[float, float], ...], width_m: float) -> dict:
    """Buffer a surveyed road centreline into a narrow map polygon."""
    if len(path) < 2:
        raise ValueError("road path requires at least two coordinates")
    half_width = width_m / 2
    left_edge: list[list[float]] = []
    right_edge: list[list[float]] = []
    for index, point in enumerate(path):
        start = path[max(0, index - 1)]
        end = path[min(len(path) - 1, index + 1)]
        bearing = bearing_between(start, end)
        left_latitude, left_longitude = destination(point[0], point[1], bearing - 90, half_width)
        right_latitude, right_longitude = destination(point[0], point[1], bearing + 90, half_width)
        left_edge.append([left_longitude, left_latitude])
        right_edge.append([right_longitude, right_latitude])
    ring = left_edge + list(reversed(right_edge))
    ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def classify_risk(probability: float) -> str:
    if probability >= 0.7:
        return "RED"
    if probability >= 0.4:
        return "YELLOW"
    return "GREEN"


def build_risk_zones(db: Session, now: datetime | None = None) -> list[RiskZoneResponse]:
    """Create deterministic demo forecasts that still react to stored incident history."""
    now = now or datetime.now(timezone.utc)
    incidents = db.scalars(select(models.Incident)).all()
    results = []
    for zone in ZONES:
        supporting = [
            item for item in incidents
            if item.category == zone.category
            and distance_meters(zone.latitude, zone.longitude, item.latitude, item.longitude) <= zone.radius_m * 1.8
        ]
        unresolved = sum(item.resolved_at is None and item.status != "REJECTED" for item in supporting)
        history_signal = min(0.12, len(supporting) * 0.012 + unresolved * 0.018)
        temporal_signal = 0.035 if now.weekday() in {4, 5} and zone.category == "WASTE" else 0.0
        probability = max(0.03, min(0.95, zone.base_probability + history_signal + temporal_signal))
        level = classify_risk(probability)
        if level == "RED":
            baseline_visits, recommended_visits = 1, 3
            recommendation = f"Increase checks from 1 to 3 today in {zone.name}."
        elif level == "YELLOW":
            baseline_visits, recommended_visits = 1, 2
            recommendation = f"Schedule 2 targeted checks during the peak window in {zone.name}."
        else:
            baseline_visits, recommended_visits = 1, 0
            recommendation = f"Skip the routine check today; monitor remotely in {zone.name}."
        if zone.inference_type == "ANALOGUE":
            baseline_visits, recommended_visits = 0, 1
            recommendation = f"Send one on-site validator to check {zone.name.split(' · ')[0]} before changing service routes; this area has no direct camera evidence."
            explanation = [
                f"Gemma contextual similarity: {round((zone.similarity_score or 0) * 100)}% match to {zone.analogue_name}",
                zone.activity_signal or zone.pattern,
                "Coverage gap: no connected camera or direct visual detection at the target area",
            ]
        else:
            explanation = [
                zone.pattern,
                f"{len(supporting)} nearby historical incident(s)",
                "Camera coverage and time-of-week signal included",
            ]
        results.append(RiskZoneResponse(
            id=zone.id,
            name=zone.name,
            borough=zone.borough,
            category=zone.category,
            subcategory=zone.subcategory,
            probability=round(probability, 2),
            risk_level=level,
            latitude=zone.latitude,
            longitude=zone.longitude,
            shape=zone.shape,
            inference_type=zone.inference_type,
            analogue_zone_id=zone.analogue_zone_id,
            analogue_name=zone.analogue_name,
            similarity_score=zone.similarity_score,
            coverage_status=zone.coverage_status,
            activity_signal=zone.activity_signal,
            area=(
                road_path_polygon(zone.path, zone.width_m)
                if zone.shape == "ROAD_PATH"
                else circle_polygon(zone.latitude, zone.longitude, zone.radius_m, uneven=False)
                if zone.shape == "ANALOGUE_AREA"
                else corridor_polygon(zone.latitude, zone.longitude, zone.bearing, zone.length_m, zone.width_m)
                if zone.shape == "CORRIDOR"
                else circle_polygon(zone.latitude, zone.longitude, zone.radius_m)
            ),
            horizon="SIMULATION · Gemma analogue inference" if zone.inference_type == "ANALOGUE" else "SIMULATION · next 24–48 hours",
            peak_window=zone.peak_window,
            baseline_visits=baseline_visits,
            recommended_visits=recommended_visits,
            recommendation=recommendation,
            explanation=explanation,
            supporting_incidents=len(supporting),
        ))
    return sorted(results, key=lambda item: item.probability, reverse=True)
