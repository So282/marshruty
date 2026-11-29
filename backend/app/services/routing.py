"""Walking-route client.

Talks to any OSRM-compatible router (self-hosted OSRM, the public FOSSGIS
foot router, ...).  When the router is unreachable and
``ROUTING_FALLBACK_ENABLED`` is on, a straight-line estimate is produced so the
product keeps working in a demo or an offline environment.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import httpx

from app.core.geo import haversine_m, interpolate_straight
logger = logging.getLogger(__name__)

WALKING_SPEED_MPS = 1.33  # ~4.8 km/h, used only for the fallback estimate


@dataclass(frozen=True, slots=True)
class BuiltLeg:
    coordinates: list[tuple[float, float]]  # (lng, lat)
    distance_m: int
    duration_s: int
    fallback: bool = False


class RoutingError(Exception):
    """The router rejected the request (no path between the points)."""


class RoutingUnavailable(Exception):
    """The router could not be reached at all."""


def _straight_line(points: Sequence[tuple[float, float]]) -> BuiltLeg:
    coords: list[tuple[float, float]] = []
    for a, b in zip(points, points[1:], strict=False):
        segment = interpolate_straight((a[1], a[0]), (b[1], b[0]), steps=16)
        if coords:
            segment = segment[1:]
        coords.extend(segment)
    distance = sum(
        haversine_m((coords[i][0], coords[i][1]), (coords[i + 1][0], coords[i + 1][1]))
        for i in range(len(coords) - 1)
    )
    return BuiltLeg(
        coordinates=coords,
        distance_m=max(int(round(distance)), 1),
        duration_s=max(int(round(distance / WALKING_SPEED_MPS)), 60),
        fallback=True,
    )


class RoutingClient:
    def __init__(
        self,
        base_url: str,
        client: httpx.AsyncClient,
        profile: str = "foot",
        *,
        fallback_enabled: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client
        self._profile = profile
        self._fallback_enabled = fallback_enabled

    async def route(self, points: Sequence[tuple[float, float]]) -> BuiltLeg:
        """Build a route through ``points`` given as (lat, lng) pairs."""
        if len(points) < 2:
            raise RoutingError("At least two points are required")
        if not self._base_url:
            return self._fallback(points)

        coords = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in points)
        url = f"{self._base_url}/route/v1/{self._profile}/{coords}"
        params = {
            "overview": "full",
            "geometries": "geojson",
            "steps": "false",
            "alternatives": "false",
        }
        try:
            response = await self._client.get(url, params=params)
        except httpx.HTTPError as exc:
            logger.warning("Routing request failed: %s", exc.__class__.__name__)
            return self._fallback(points)

        data = self._safe_json(response)
        code = data.get("code") if isinstance(data, dict) else None

        if response.status_code >= 500:
            logger.warning("Routing service returned %s", response.status_code)
            return self._fallback(points)
        if code in ("NoRoute", "NoSegment", "NoTrips"):
            raise RoutingError("No walkable route between the given points")
        if response.status_code != 200 or code != "Ok":
            if 400 <= response.status_code < 500:
                raise RoutingError("Routing request was rejected")
            return self._fallback(points)

        try:
            best = data["routes"][0]
            coordinates = [(float(c[0]), float(c[1])) for c in best["geometry"]["coordinates"]]
            distance = int(round(float(best["distance"])))
            duration = int(round(float(best["duration"])))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            logger.warning("Malformed routing response")
            return self._fallback(points)
        if len(coordinates) < 2:
            raise RoutingError("Route geometry is degenerate")

        # The engine can snap several nearby waypoints onto the same road node and
        # return a zero-length route. Fall back to the estimate instead of failing.
        straight = sum(
            haversine_m((a[1], a[0]), (b[1], b[0]))
            for a, b in zip(points, points[1:], strict=False)
        )
        if distance < 5 or (straight > 30 and distance < straight * 0.6):
            logger.info(
                "Router returned a degenerate route (%.1f m for %.1f m straight)",
                distance,
                straight,
            )
            return self._fallback(points)
        return BuiltLeg(coordinates=coordinates, distance_m=distance, duration_s=duration)

    def _fallback(self, points: Sequence[tuple[float, float]]) -> BuiltLeg:
        if not self._fallback_enabled:
            raise RoutingUnavailable("Routing service is unavailable")
        logger.info("Using straight-line route fallback for %d points", len(points))
        return _straight_line(points)

    @staticmethod
    def _safe_json(response: httpx.Response):
        try:
            return response.json()
        except ValueError:
            return None
