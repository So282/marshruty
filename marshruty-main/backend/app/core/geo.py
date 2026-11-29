"""Pure geo helpers (no third-party dependencies)."""

import math
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_DEG_LAT = 111_320.0

# (lng, lat) — GeoJSON / PostGIS axis order
Coordinate = Sequence[float]


def haversine_m(a: Coordinate, b: Coordinate) -> float:
    lng1, lat1 = math.radians(a[0]), math.radians(a[1])
    lng2, lat2 = math.radians(b[0]), math.radians(b[1])
    d_lat = lat2 - lat1
    d_lng = lng2 - lng1
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lng / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def path_length_m(coords: Sequence[Coordinate]) -> float:
    return sum(haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1))


def to_linestring_wkt(coords: Sequence[Coordinate]) -> str:
    return "LINESTRING(" + ", ".join(f"{c[0]:.7f} {c[1]:.7f}" for c in coords) + ")"


def to_geojson(coords: Sequence[Coordinate]) -> dict[str, Any]:
    return {
        "type": "LineString",
        "coordinates": [[round(float(c[0]), 6), round(float(c[1]), 6)] for c in coords],
    }


def coords_from_geojson(geometry: dict[str, Any] | str) -> list[Coordinate]:
    import json

    data = json.loads(geometry) if isinstance(geometry, str) else geometry
    return [(float(c[0]), float(c[1])) for c in data.get("coordinates", [])]


def bounds_of(coords: Sequence[Coordinate]) -> dict[str, float]:
    """Bounding box + centroid (lng, lat order preserved) for a polyline."""
    if not coords:
        return {
            "center_lat": 0.0,
            "center_lng": 0.0,
            "bbox_min_lat": 0.0,
            "bbox_min_lng": 0.0,
            "bbox_max_lat": 0.0,
            "bbox_max_lng": 0.0,
        }
    lngs = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    return {
        "center_lat": round(sum(lats) / len(lats), 6),
        "center_lng": round(sum(lngs) / len(lngs), 6),
        "bbox_min_lat": min(lats),
        "bbox_min_lng": min(lngs),
        "bbox_max_lat": max(lats),
        "bbox_max_lng": max(lngs),
    }


def _point_segment_distance(p: Coordinate, a: Coordinate, b: Coordinate) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def simplify_coords(coords: Sequence[Coordinate], tolerance: float) -> list[Coordinate]:
    """Iterative Ramer–Douglas–Peucker simplification (tolerance in degrees)."""
    n = len(coords)
    if n <= 2 or tolerance <= 0:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        max_dist, index = 0.0, -1
        for i in range(start + 1, end):
            dist = _point_segment_distance(coords[i], coords[start], coords[end])
            if dist > max_dist:
                max_dist, index = dist, i
        if index != -1 and max_dist > tolerance:
            keep[index] = True
            stack.append((start, index))
            stack.append((index, end))
    return [c for c, k in zip(coords, keep, strict=True) if k]


def order_points_nearest(start: Coordinate, points: Sequence[Coordinate]) -> list[Coordinate]:
    """Greedy nearest-neighbour ordering — good enough for a walking route."""
    remaining = list(points)
    ordered: list[Coordinate] = []
    current = start
    while remaining:
        nearest = min(remaining, key=lambda p: haversine_m(current, p))
        ordered.append(nearest)
        remaining.remove(nearest)
        current = nearest
    return ordered


def interpolate_straight(a: Coordinate, b: Coordinate, steps: int = 24) -> list[Coordinate]:
    """Densify a straight segment so the polyline follows the globe nicely."""
    return [
        (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        for i in range(steps + 1)
    ]


def bucket_start(day: date, granularity: str) -> date:
    if granularity == "day":
        return day
    if granularity == "week":  # ISO week, same as date_trunc('week')
        return day - timedelta(days=day.weekday())
    if granularity == "month":
        return day.replace(day=1)
    raise ValueError(f"Unknown granularity: {granularity}")


def iter_buckets(date_from: date, date_to: date, granularity: str) -> list[date]:
    """All bucket start dates covering [date_from, date_to], matching date_trunc()."""
    current = bucket_start(date_from, granularity)
    buckets: list[date] = []
    while current <= date_to:
        buckets.append(current)
        if granularity == "day":
            current += timedelta(days=1)
        elif granularity == "week":
            current += timedelta(days=7)
        else:
            current = (
                current.replace(year=current.year + 1, month=1)
                if current.month == 12
                else current.replace(month=current.month + 1)
            )
    return buckets
