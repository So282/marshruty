"""Shared test helpers: deterministic routing/geo fakes, user factories, request shortcuts."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.geo import path_length_m
from app.core.security import hash_password
from app.db.models import User
from app.services.external import POI, GeoPlace
from app.services.routing import BuiltLeg, RoutingError, RoutingUnavailable

PASSWORD = "Passw0rd!x"

# Amsterdam (Dam square area) and Utrecht — ~35 km apart
AMS_A = {"lat": 52.3702, "lng": 4.8952}
AMS_B = {"lat": 52.3731, "lng": 4.8922}
AMS_CENTER = {"lat": 52.3702, "lng": 4.8952}
UTR_A = {"lat": 52.0907, "lng": 5.1214}
UTR_B = {"lat": 52.1007, "lng": 5.1214}
UTR_C = {"lat": 52.1007, "lng": 5.1414}
UTR_CENTER = {"lat": 52.09737, "lng": 5.12807}

WALKING_SPEED_MPS = 1.4


class FakeRouter:
    """Deterministic, offline replacement for :class:`app.services.routing.RoutingClient`.

    The returned polyline is the input path with an extra midpoint per segment;
    distance is the real haversine length of that polyline and duration follows
    a plausible walking speed, so assertions stay meaningful.
    """

    def __init__(self) -> None:
        self.mode = "ok"  # ok | no_route | unavailable | fallback
        self.calls = 0
        self.last_points: list[tuple[float, float]] = []

    def straight_geometry(self, points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
        geometry: list[tuple[float, float]] = []
        for start, end in zip(points, points[1:], strict=False):
            geometry.append((start[1], start[0]))  # (lng, lat)
            geometry.append(((start[1] + end[1]) / 2, (start[0] + end[0]) / 2))
        if points:
            geometry.append((points[-1][1], points[-1][0]))
        return geometry

    async def route(self, points: Sequence[tuple[float, float]]) -> BuiltLeg:
        self.calls += 1
        pairs = [(float(lat), float(lng)) for lat, lng in points]
        self.last_points = pairs
        if len(pairs) < 2:
            raise RoutingError("At least two points are required")
        if self.mode == "no_route":
            raise RoutingError("No walkable route between the given points")
        if self.mode == "unavailable":
            raise RoutingUnavailable("Routing service is unavailable")
        geometry = self.straight_geometry(pairs)
        distance = int(round(path_length_m(geometry)))
        return BuiltLeg(
            coordinates=geometry,
            distance_m=distance,
            duration_s=int(round(distance / WALKING_SPEED_MPS)),
            fallback=self.mode == "fallback",
        )


DEFAULT_POIS = (
    POI(
        external_id="node/1",
        name="Vondelpark",
        category="nature",
        category_label="природа",
        lat=52.3708,
        lng=4.8940,
        address="Vondelpark",
    ),
    POI(
        external_id="node/2",
        name="Rijksmuseum",
        category="culture",
        category_label="культура",
        lat=52.3716,
        lng=4.8960,
        address="Museumstraat 1",
    ),
    POI(
        external_id="node/3",
        name="Royal Palace",
        category="history",
        category_label="история",
        lat=52.3699,
        lng=4.8951,
        address="Dam 1",
    ),
    POI(
        external_id="node/4",
        name="Cafe de Jaren",
        category="food",
        category_label="еда",
        lat=52.3719,
        lng=4.8935,
        address="Nieuwe Doelenstraat 20",
    ),
    POI(
        external_id="node/5",
        name="Canal viewpoint",
        category="view",
        category_label="вид",
        lat=52.3726,
        lng=4.8971,
        address="",
    ),
    POI(
        external_id="node/6",
        name="Dam Square",
        category="sight",
        category_label="достопримечательность",
        lat=52.3695,
        lng=4.8955,
        address="Dam",
    ),
)

DEFAULT_CITIES = (
    GeoPlace(
        display_name="Amsterdam, North Holland, Netherlands",
        city="Amsterdam",
        region="North Holland",
        lat=52.3676,
        lng=4.9041,
    ),
    GeoPlace(
        display_name="Utrecht, Netherlands",
        city="Utrecht",
        region="Utrecht",
        lat=52.0907,
        lng=5.1214,
    ),
)


class FakeExternal:
    """Offline stand-in for :class:`app.services.external.ExternalServices`."""

    def __init__(self) -> None:
        self.pois_result: list[POI] | None = list(DEFAULT_POIS)
        self.cities_result: list[GeoPlace] | None = list(DEFAULT_CITIES)
        self.reverse_returns_none = False
        self.poi_calls = 0
        self.city_calls = 0
        self.reverse_calls = 0

    async def search_cities(self, query: str, limit: int = 6) -> list[GeoPlace]:
        self.city_calls += 1
        cities = self.cities_result or []
        return list(cities)[:limit]

    async def reverse(self, lat: float, lng: float) -> GeoPlace | None:
        self.reverse_calls += 1
        if self.reverse_returns_none:
            return None
        city = "Utrecht" if lng > 5.05 else "Amsterdam"
        return GeoPlace(
            display_name=f"{city}, Netherlands",
            city=city,
            region="Utrecht" if city == "Utrecht" else "North Holland",
            lat=lat,
            lng=lng,
        )

    async def pois(
        self,
        lat: float,
        lng: float,
        radius_m: int,
        categories: Iterable[str] | None = None,
        limit: int = 120,
    ) -> list[POI]:
        self.poi_calls += 1
        selected = list(categories or [])
        pois = list(self.pois_result or [])
        if selected:
            pois = [p for p in pois if p.category in selected]
        return pois[:limit]


@dataclass
class Actor:
    id: int
    email: str
    username: str
    role: str
    tokens: dict[str, Any]

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens['access_token']}"}


async def create_user_in_db(
    app,
    *,
    email: str,
    username: str,
    role: str = "user",
    is_active: bool = True,
    password: str = PASSWORD,
) -> int:
    async with app.state.session_factory() as session:
        user = User(
            email=email,
            username=username,
            password_hash=hash_password(password, 4),
            role=role,
            is_active=is_active,
        )
        session.add(user)
        await session.commit()
        return user.id


async def login(client: httpx.AsyncClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


async def make_actor(app, client: httpx.AsyncClient, name: str, role: str = "user") -> Actor:
    email = f"{name}@example.com"
    user_id = await create_user_in_db(app, email=email, username=name, role=role)
    tokens = await login(client, email)
    return Actor(id=user_id, email=email, username=name, role=role, tokens=tokens)


def route_payload(
    name: str = "Morning walk",
    waypoints: list[dict[str, float]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    return {"name": name, "waypoints": waypoints or [AMS_A, AMS_B], **extra}


async def create_route(
    client: httpx.AsyncClient, actor: Actor, name: str = "Morning walk", **kwargs: Any
) -> dict[str, Any]:
    response = await client.post(
        "/api/routes", json=route_payload(name, **kwargs), headers=actor.headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_tag(
    client: httpx.AsyncClient, staff: Actor, name: str, color: str | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name}
    if color is not None:
        body["color"] = color
    response = await client.post("/api/tags", json=body, headers=staff.headers)
    assert response.status_code == 201, response.text
    return response.json()


async def create_review(
    client: httpx.AsyncClient,
    actor: Actor,
    route_id: int,
    rating: int = 5,
    text: str = "",
) -> dict[str, Any]:
    response = await client.post(
        f"/api/routes/{route_id}/reviews",
        json={"rating": rating, "text": text},
        headers=actor.headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
