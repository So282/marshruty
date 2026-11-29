"""Unit tests for the OSRM-compatible routing client (:mod:`app.services.routing`)."""

from contextlib import asynccontextmanager
from urllib.parse import unquote

import httpx
import pytest

from app.services.routing import BuiltLeg, RoutingClient, RoutingError, RoutingUnavailable

POINTS = [(52.37, 4.89), (52.38, 4.90)]  # (lat, lng)


def ok_body(**route) -> dict:
    geometry = {"type": "LineString", "coordinates": [[4.89, 52.37], [4.9, 52.38]]}
    base = {"distance": 1234.4, "duration": 900.6, "geometry": geometry}
    return {"code": "Ok", "routes": [{**base, **route}]}


@asynccontextmanager
async def client_for(handler, *, fallback_enabled: bool = True):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        yield RoutingClient("http://router/", http, "foot", fallback_enabled=fallback_enabled)


async def test_builds_url_with_lng_lat_order_and_parses_response():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = unquote(request.url.path)
        seen["query"] = dict(request.url.params)
        return httpx.Response(200, json=ok_body())

    async with client_for(handler) as router:
        leg = await router.route(POINTS)

    assert seen["path"] == "/route/v1/foot/4.890000,52.370000;4.900000,52.380000"
    assert seen["query"]["geometries"] == "geojson"
    assert seen["query"]["overview"] == "full"
    assert isinstance(leg, BuiltLeg)
    assert leg.distance_m == 1234 and leg.duration_s == 901
    assert leg.coordinates == [(4.89, 52.37), (4.9, 52.38)]
    assert leg.fallback is False


@pytest.mark.parametrize("code", ["NoRoute", "NoSegment", "NoTrips"])
async def test_no_route_maps_to_routing_error(code):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"code": code, "message": "x"})

    async with client_for(handler) as router:
        with pytest.raises(RoutingError):
            await router.route(POINTS)


async def test_other_4xx_is_a_routing_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"code": "InvalidQuery", "message": "x"})

    async with client_for(handler) as router:
        with pytest.raises(RoutingError):
            await router.route(POINTS)


@pytest.mark.parametrize(
    "handler",
    [
        lambda r: httpx.Response(500, text="boom"),
        lambda r: httpx.Response(200, text="<html>nope</html>"),
        lambda r: httpx.Response(200, json={"code": "Ok", "routes": []}),
        lambda r: httpx.Response(200, json={"code": "Ok", "routes": [{"distance": "x"}]}),
    ],
)
async def test_upstream_failures_use_the_straight_line_fallback(handler):
    async with client_for(handler) as router:
        leg = await router.route(POINTS)

    assert leg.fallback is True
    assert leg.coordinates[0] == pytest.approx((4.89, 52.37))
    assert leg.coordinates[-1] == pytest.approx((4.9, 52.38))
    # one midpoint per segment => 3 coordinates for two input points
    assert len(leg.coordinates) >= 3
    assert 1200 < leg.distance_m < 1400
    assert 900 < leg.duration_s < 1100  # ~4.8 km/h walking estimate


async def test_network_errors_use_the_fallback():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with client_for(handler) as router:
        leg = await router.route(POINTS)
    assert leg.fallback is True and leg.distance_m > 0


async def test_fallback_can_be_disabled():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with client_for(handler, fallback_enabled=False) as router:
        with pytest.raises(RoutingUnavailable):
            await router.route(POINTS)


async def test_empty_base_url_never_calls_http():
    def handler(_request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("HTTP must not be used when the router URL is empty")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        router = RoutingClient("", http, "foot")
        leg = await router.route(POINTS)
    assert leg.fallback is True and leg.distance_m > 0


async def test_at_least_two_points_are_required():
    async with client_for(lambda r: httpx.Response(200, json=ok_body())) as router:
        with pytest.raises(RoutingError):
            await router.route([(52.37, 4.89)])


async def test_degenerate_geometry_is_rejected():
    body = ok_body(geometry={"type": "LineString", "coordinates": [[4.89, 52.37]]})

    async with client_for(lambda r: httpx.Response(200, json=body)) as router:
        with pytest.raises(RoutingError):
            await router.route(POINTS)
