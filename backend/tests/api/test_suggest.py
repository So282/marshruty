from sqlalchemy import func, select

from app.db.models import Place, Route
from tests.helpers import AMS_CENTER

URL = "/api/routes/suggest"


def calm_names():
    # calm still mixes scenery with a food stop
    return {"Vondelpark", "Canal viewpoint", "Dam Square", "Cafe de Jaren"}


async def test_suggest_builds_a_route_through_nearby_places(client, fake_external):
    r = await client.post(
        URL,
        json={**AMS_CENTER, "radius": 1500, "duration_min": 60, "mood": "calm"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["geometry"]["type"] == "LineString"
    assert len(body["geometry"]["coordinates"]) >= 2
    assert body["distance"] > 0 and body["duration"] > 0
    assert body["city"] == "Amsterdam"
    assert body["fallback"] is False
    assert isinstance(body["message"], str)  # may hint that the loop is shorter than requested
    assert {stop["name"] for stop in body["stops"]} == calm_names()
    assert [stop["order"] for stop in body["stops"]] == list(range(1, len(body["stops"]) + 1))
    categories = {stop["category"] for stop in body["stops"]}
    assert "food" in categories
    assert categories & {"nature", "view", "sight"}
    assert body["stops"][0]["category"] != "food"  # a walk starts with a place to see
    assert all(isinstance(stop["place_id"], int) for stop in body["stops"])
    assert fake_external.poi_calls == 1
    # suggestions are not persisted as routes, but the POIs are cached in the DB
    assert (await client.get("/api/routes")).json()["total"] == 0


async def test_suggest_keeps_food_and_scenery_balanced_for_every_mood(client):
    for mood in ("calm", "explore", "food", "nature"):
        r = await client.post(
            URL, json={**AMS_CENTER, "radius": 1500, "duration_min": 60, "mood": mood}
        )
        assert r.status_code == 200, (mood, r.text)
        categories = {stop["category"] for stop in r.json()["stops"]}
        assert "food" in categories, (mood, categories)
        assert categories & {"nature", "view", "sight", "culture", "history"}, (mood, categories)


async def test_suggest_respects_explicit_categories(client, fake_external):
    r = await client.post(
        URL,
        json={**AMS_CENTER, "radius": 1500, "duration_min": 45, "categories": ["food"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert [stop["category"] for stop in body["stops"]] == ["food"]


async def test_suggest_without_places_returns_an_empty_suggestion(client, fake_external):
    fake_external.pois_result = []
    r = await client.post(
        URL, json={**AMS_CENTER, "radius": 800, "duration_min": 30, "mood": "nature"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["stops"] == []
    assert (body["distance"], body["duration"]) == (0, 0)
    assert body["message"]
    assert body["geometry"]["coordinates"] == [
        [AMS_CENTER["lng"], AMS_CENTER["lat"]],
        [AMS_CENTER["lng"], AMS_CENTER["lat"]],
    ]


async def test_suggest_propagates_the_router_fallback_flag(client, fake_router):
    fake_router.mode = "fallback"
    r = await client.post(URL, json={**AMS_CENTER, "duration_min": 60, "mood": "calm"})
    assert r.status_code == 200
    assert r.json()["fallback"] is True


async def test_suggest_unknown_category_is_harmless(client):
    r = await client.post(URL, json={**AMS_CENTER, "duration_min": 30, "categories": ["bogus"]})
    assert r.status_code == 200
    assert r.json()["stops"] == []


async def test_suggest_validation(client):
    for bad in (
        {"lng": 4.89},
        {**AMS_CENTER, "radius": 100},
        {**AMS_CENTER, "radius": 7000},
        {**AMS_CENTER, "duration_min": 10},
        {**AMS_CENTER, "duration_min": 400},
        {"lat": 91, "lng": 4.89},
        {**AMS_CENTER, "mood": "party"},
        {**AMS_CENTER, "categories": ["food"] * 7},
    ):
        assert (await client.post(URL, json=bad)).status_code == 422, bad


async def test_suggest_persists_and_reuses_places(app, client, fake_external):
    await client.post(URL, json={**AMS_CENTER, "radius": 1500, "duration_min": 60, "mood": "calm"})
    async with app.state.session_factory() as session:
        # every POI matching the (now balanced) calm categories is stored
        assert await session.scalar(select(func.count()).select_from(Place)) == 4
    # the same query is served from the KV cache, without another external call
    await client.post(URL, json={**AMS_CENTER, "radius": 1500, "duration_min": 60, "mood": "calm"})
    assert fake_external.poi_calls == 1
    async with app.state.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Place)) == 4
        assert await session.scalar(select(func.count()).select_from(Route)) == 0
