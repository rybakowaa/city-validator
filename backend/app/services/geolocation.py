import math

from geoalchemy2.elements import WKTElement

from ..models import Camera
from .calibration import project


EARTH_RADIUS_M = 6_371_008.8


def distance_meters(latitude_a: float, longitude_a: float, latitude_b: float, longitude_b: float) -> float:
    """Great-circle distance between two WGS84 coordinates."""
    lat_a = math.radians(latitude_a)
    lat_b = math.radians(latitude_b)
    delta_lat = lat_b - lat_a
    delta_lon = math.radians(longitude_b - longitude_a)
    value = math.sin(delta_lat / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(value))


def destination(latitude: float, longitude: float, bearing: float, distance_m: float) -> tuple[float, float]:
    lat1 = math.radians(latitude)
    lon1 = math.radians(longitude)
    angle = distance_m / EARTH_RADIUS_M
    direction = math.radians(bearing)
    lat2 = math.asin(math.sin(lat1) * math.cos(angle) + math.cos(lat1) * math.sin(angle) * math.cos(direction))
    lon2 = lon1 + math.atan2(
        math.sin(direction) * math.sin(angle) * math.cos(lat1),
        math.cos(angle) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), ((math.degrees(lon2) + 540) % 360) - 180


def estimate_area(camera: Camera, bbox: list[float], homography: list[float] | None = None) -> dict:
    x_center = (bbox[0] + bbox[2]) / 2
    bottom = bbox[3]
    bearing = (camera.heading + (x_center - 0.5) * camera.horizontal_fov) % 360
    estimated_distance = max(7.0, min(55.0, 52.0 - bottom * 45.0))
    if homography:
        center = project(homography, x_center, bottom)
        radius = 4.0
        corners = [destination(center[0], center[1], angle, radius) for angle in (225, 315, 45, 135, 225)]
        coordinates = [[[point[1], point[0]] for point in corners]]
        wkt_points = ", ".join(f"{lon} {lat}" for lon, lat in coordinates[0])
        return {
            "bearing": bearing,
            "uncertainty_m": radius * 2,
            "latitude": center[0],
            "longitude": center[1],
            "geojson": {"type": "Polygon", "coordinates": coordinates},
            "geometry": WKTElement(f"POLYGON(({wkt_points}))", srid=4326),
        }
    near_distance = max(4.0, estimated_distance * 0.55)
    far_distance = estimated_distance * 1.55
    angular_uncertainty = max(5.0, (bbox[2] - bbox[0]) * camera.horizontal_fov / 2 + 4)
    bearings = [bearing - angular_uncertainty, bearing + angular_uncertainty]
    near_left = destination(camera.latitude, camera.longitude, bearings[0], near_distance)
    far_left = destination(camera.latitude, camera.longitude, bearings[0], far_distance)
    far_right = destination(camera.latitude, camera.longitude, bearings[1], far_distance)
    near_right = destination(camera.latitude, camera.longitude, bearings[1], near_distance)
    coordinates = [[
        [near_left[1], near_left[0]],
        [far_left[1], far_left[0]],
        [far_right[1], far_right[0]],
        [near_right[1], near_right[0]],
        [near_left[1], near_left[0]],
    ]]
    center = destination(camera.latitude, camera.longitude, bearing, estimated_distance)
    wkt_points = ", ".join(f"{lon} {lat}" for lon, lat in coordinates[0])
    return {
        "bearing": bearing,
        "uncertainty_m": far_distance - near_distance,
        "latitude": center[0],
        "longitude": center[1],
        "geojson": {"type": "Polygon", "coordinates": coordinates},
        "geometry": WKTElement(f"POLYGON(({wkt_points}))", srid=4326),
    }
