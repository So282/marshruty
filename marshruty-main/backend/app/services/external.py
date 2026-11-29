"""OpenStreetMap-backed geocoding and points of interest.

Both providers are free and need no API key, which is what makes the product
work in any Russian city out of the box.  For high traffic, run Nominatim and
Overpass yourself and point ``GEOCODER_URL`` / ``POI_URL`` at them.
"""

import asyncio
import logging
import math
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# category -> list of Overpass tag filters
POI_CATEGORIES: dict[str, tuple[str, ...]] = {
    "food": (
        '["amenity"~"^(cafe|restaurant|bakery|bar|fast_food|ice_cream)$"]',
        '["shop"="bakery"]',
    ),
    "culture": (
        '["tourism"~"^(museum|gallery|attraction|artwork)$"]',
        '["amenity"~"^(theatre|cinema|arts_centre)$"]',
    ),
    "history": (
        '["historic"~"^(monument|memorial|castle|ruins|archaeological_site)$"]',
        '["amenity"="place_of_worship"]',
    ),
    "nature": (
        '["leisure"~"^(park|garden|nature_reserve)$"]',
        '["landuse"~"^(forest|meadow|recreation_ground)$"]',
    ),
    "view": ('["tourism"="viewpoint"]', '["man_made"~"^(tower|bridge)$"]'),
    "sight": (
        '["tourism"="attraction"]',
        '["amenity"="fountain"]',
        '["building"~"^(cathedral|church|mosque|temple)$"]',
    ),
}

CATEGORY_LABELS: dict[str, str] = {
    "food": "еда",
    "culture": "культура",
    "history": "история",
    "nature": "природа",
    "view": "вид",
    "sight": "достопримечательность",
}

# keyword queries for the Nominatim fallback provider
_NOMINATIM_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("кафе", "food"),
    ("ресторан", "food"),
    ("музей", "culture"),
    ("театр", "culture"),
    ("памятник", "history"),
    ("парк", "nature"),
    ("сквер", "nature"),
    ("смотровая площадка", "view"),
    ("достопримечательность", "sight"),
)


def _category_for(tags: dict[str, str]) -> tuple[str, str]:
    """Map OSM tags to (category, human label)."""
    amenity = tags.get("amenity", "")
    tourism = tags.get("tourism", "")
    leisure = tags.get("leisure", "")
    historic = tags.get("historic", "")
    if amenity in {"cafe", "restaurant", "bakery", "bar", "fast_food", "ice_cream"} or (
        tags.get("shop") == "bakery"
    ):
        return "food", CATEGORY_LABELS["food"]
    if tourism in {"museum", "gallery", "artwork"} or amenity in {
        "theatre",
        "cinema",
        "arts_centre",
    }:
        return "culture", CATEGORY_LABELS["culture"]
    if historic:
        return "history", CATEGORY_LABELS["history"]
    if leisure in {"park", "garden", "nature_reserve"}:
        return "nature", CATEGORY_LABELS["nature"]
    if tourism == "viewpoint":
        return "view", CATEGORY_LABELS["view"]
    return "sight", CATEGORY_LABELS["sight"]


@dataclass(frozen=True, slots=True)
class POI:
    external_id: str
    name: str
    category: str
    category_label: str
    lat: float
    lng: float
    address: str


@dataclass(frozen=True, slots=True)
class GeoPlace:
    display_name: str
    city: str
    region: str
    lat: float
    lng: float


class ExternalServices:
    def __init__(self, client: httpx.AsyncClient, settings) -> None:
        self._client = client
        self._settings = settings
        self._semaphore = asyncio.Semaphore(4)
        # Overpass regularly answers 502/504 under load; stop hammering it for a while.
        self._overpass_failures = 0
        self._overpass_skip_until = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self._settings.external_services_enabled)

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self._settings.external_user_agent,
            "Accept-Language": "ru,en;q=0.7",
        }

    async def search_cities(self, query: str, limit: int = 6) -> list[GeoPlace]:
        if not self.enabled or not query.strip():
            return []
        params: dict[str, Any] = {
            "q": query.strip(),
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": limit,
            "accept-language": "ru",
        }
        async with self._semaphore:
            try:
                response = await self._client.get(
                    f"{self._settings.geocoder_url}/search",
                    params=params,
                    headers=self._headers(),
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Geocoder search failed: %s", exc.__class__.__name__)
                return []
        return [self._to_geo_place(item) for item in payload if isinstance(item, dict)]

    async def reverse(self, lat: float, lng: float) -> GeoPlace | None:
        if not self.enabled:
            return None
        params = {
            "lat": f"{lat:.6f}",
            "lon": f"{lng:.6f}",
            "format": "jsonv2",
            "addressdetails": 1,
            "zoom": 14,
            "accept-language": "ru",
        }
        async with self._semaphore:
            try:
                response = await self._client.get(
                    f"{self._settings.geocoder_url}/reverse",
                    params=params,
                    headers=self._headers(),
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("Reverse geocoding failed: %s", exc.__class__.__name__)
                return None
        if not isinstance(payload, dict) or "error" in payload:
            return None
        return self._to_geo_place(payload)

    async def pois(
        self,
        lat: float,
        lng: float,
        radius_m: int,
        categories: Iterable[str] | None = None,
        limit: int = 120,
    ) -> list[POI]:
        if not self.enabled:
            return []
        selected = [c for c in (categories or POI_CATEGORIES) if c in POI_CATEGORIES]
        if not selected:
            selected = list(POI_CATEGORIES)
        pois = await self._overpass_pois(lat, lng, radius_m, selected, limit)
        if pois:
            return pois
        # Overpass frequently rate-limits public clients; Nominatim covers the same
        # ground with a much lighter query and is the dependable fallback.
        return await self._nominatim_pois(lat, lng, radius_m, selected, limit)

    async def _overpass_pois(
        self, lat: float, lng: float, radius_m: int, selected: list[str], limit: int
    ) -> list[POI]:
        if time.monotonic() < self._overpass_skip_until:
            return []
        filters = [f for category in selected for f in POI_CATEGORIES[category]]
        body_parts = [f"  node{f}(around:{radius_m},{lat:.6f},{lng:.6f});" for f in filters]
        body_parts += [f"  way{f}(around:{radius_m},{lat:.6f},{lng:.6f});" for f in filters]
        query = (
            "[out:json][timeout:20];\n(\n" + "\n".join(body_parts) + "\n);\n"
            f"out center {limit};"
        )
        async with self._semaphore:
            try:
                response = await self._client.post(
                    self._settings.poi_url,
                    data={"data": query},
                    headers=self._headers(),
                    timeout=min(self._settings.external_timeout_seconds, 8.0),
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                self._overpass_failures += 1
                if self._overpass_failures >= 1:
                    self._overpass_skip_until = time.monotonic() + 300
                logger.info(
                    "Overpass unavailable (%s), using Nominatim for 5 minutes",
                    type(exc).__name__,
                )
                return []
        self._overpass_failures = 0

        pois: list[POI] = []
        for element in payload.get("elements", []) if isinstance(payload, dict) else []:
            tags = element.get("tags") or {}
            name = (tags.get("name:ru") or tags.get("name") or "").strip()
            if not name:
                continue
            if element.get("type") == "node":
                plat, plng = element.get("lat"), element.get("lon")
            else:
                center = element.get("center") or {}
                plat, plng = center.get("lat"), center.get("lon")
            if plat is None or plng is None:
                continue
            category, label = _category_for(tags)
            external_id = f"{element.get('type')}/{element.get('id')}"
            street = tags.get("addr:street", "")
            house = tags.get("addr:housenumber", "")
            address = ", ".join(part for part in (street, house) if part)
            pois.append(
                POI(
                    external_id=external_id,
                    name=name[:255],
                    category=category,
                    category_label=label,
                    lat=float(plat),
                    lng=float(plng),
                    address=address[:255],
                )
            )
        return pois

    async def _nominatim_pois(
        self, lat: float, lng: float, radius_m: int, selected: list[str], limit: int
    ) -> list[POI]:
        dlat = radius_m / 111_320.0
        dlng = radius_m / max(111_320.0 * math.cos(math.radians(lat)), 1.0)
        viewbox = f"{lng - dlng:.6f},{lat + dlat:.6f},{lng + dlng:.6f},{lat - dlat:.6f}"
        seen: dict[str, POI] = {}
        for keyword, category in _NOMINATIM_KEYWORDS:
            if category not in selected:
                continue
            params = {
                "q": keyword,
                "viewbox": viewbox,
                "bounded": 1,
                "format": "jsonv2",
                "limit": min(limit, 40),
                "addressdetails": 0,
                "accept-language": "ru",
            }
            async with self._semaphore:
                try:
                    response = await self._client.get(
                        f"{self._settings.geocoder_url}/search",
                        params=params,
                        headers=self._headers(),
                    )
                    response.raise_for_status()
                    payload = response.json()
                except (httpx.HTTPError, ValueError):
                    continue
            for item in payload if isinstance(payload, list) else []:
                name = str(item.get("name") or "").strip()
                if not name:
                    display = str(item.get("display_name") or "")
                    name = display.split(",")[0].strip()
                if not name:
                    continue
                try:
                    plat = float(item.get("lat"))
                    plng = float(item.get("lon"))
                except (TypeError, ValueError):
                    continue
                external_id = f"{item.get('osm_type', 'n')}/{item.get('osm_id', name)}"
                marker = f"{name}@{plat:.5f},{plng:.5f}"
                if marker in seen:
                    continue
                label = CATEGORY_LABELS.get(category, category)
                seen[marker] = POI(
                    external_id=external_id,
                    name=name[:255],
                    category=category,
                    category_label=label,
                    lat=plat,
                    lng=plng,
                    address="",
                )
            await asyncio.sleep(0.35)  # respect the public Nominatim usage policy
        return list(seen.values())

    @staticmethod
    def _to_geo_place(item: dict[str, Any]) -> GeoPlace:
        address = item.get("address") or {}
        city = (
            address.get("city")
            or address.get("town")
            or address.get("village")
            or address.get("municipality")
            or address.get("state")
            or ""
        )
        return GeoPlace(
            display_name=str(item.get("display_name") or city or ""),
            city=str(city),
            region=str(address.get("state") or address.get("region") or ""),
            lat=float(item.get("lat") or 0.0),
            lng=float(item.get("lon") or 0.0),
        )
