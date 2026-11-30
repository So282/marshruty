from tests.helpers import AMS_CENTER


async def test_geo_search_returns_fixed_places(client):
    r = await client.get("/api/geo/search", params={"q": "Amsterdam"})
    assert r.status_code == 200
    items = r.json()["items"]
    assert [item["city"] for item in items] == ["Amsterdam", "Utrecht"]
    assert set(items[0]) == {"display_name", "city", "region", "lat", "lng"}
    limited = await client.get("/api/geo/search", params={"q": "Amsterdam", "limit": 1})
    assert len(limited.json()["items"]) == 1


async def test_geo_search_validation(client):
    assert (await client.get("/api/geo/search")).status_code == 422
    assert (await client.get("/api/geo/search", params={"q": "a"})).status_code == 422
    assert (await client.get("/api/geo/search", params={"q": "x" * 121})).status_code == 422
    assert (await client.get("/api/geo/search", params={"q": "Amsterdam", "limit": 11})).status_code == 422


async def test_reverse_geocode(client, fake_external):
    r = await client.get("/api/geo/reverse", params={"lat": 52.3702, "lng": 4.8952})
    assert r.status_code == 200
    body = r.json()
    assert body["city"] == "Amsterdam" and body["lat"] == 52.3702 and body["lng"] == 4.8952
    assert fake_external.reverse_calls == 1

    fake_external.reverse_returns_none = True
    missing = await client.get("/api/geo/reverse", params={"lat": 0.0, "lng": 0.0})
    assert missing.status_code == 200 and missing.json() is None
    assert (
        await client.get("/api/geo/reverse", params={"lat": 91, "lng": 4.89})
    ).status_code == 422


async def test_places_returns_weighted_categories(client):
    r = await client.get("/api/places", params={**AMS_CENTER, "radius": 1500})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 6 and len(body["items"]) == 6
    assert body["city"] == "Amsterdam"
    item = body["items"][0]
    assert set(item) == {
        "id",
        "name",
        "category",
        "category_label",
        "lat",
        "lng",
        "address",
        "city",
        "rating_avg",
        "reviews_count",
        "summary",
        "why",
        "pros",
        "cons",
        "price_level",
        "price_hint",
    }
    assert item["rating_avg"] == 0.0 and item["reviews_count"] == 0
    assert item["summary"] and item["why"]
    assert isinstance(item["pros"], list) and isinstance(item["cons"], list)
    assert item["category_label"] and item["category_label"] != item["category"]

    food = await client.get(
        "/api/places", params={**AMS_CENTER, "radius": 1500, "categories": "food"}
    )
    assert [i["category"] for i in food.json()["items"]] == ["food"]


async def test_places_are_cached_in_kv_and_db(client, app, fake_external):
    first = await client.get("/api/places", params={**AMS_CENTER, "radius": 1500})
    second = await client.get("/api/places", params={**AMS_CENTER, "radius": 1500})
    assert first.json() == second.json()
    assert fake_external.poi_calls == 1
    assert fake_external.reverse_calls == 1  # the city lookup is cached as well
    from sqlalchemy import func, select

    from app.db.models import Place

    async with app.state.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Place)) == 6


async def test_places_fall_back_to_the_database_when_the_provider_is_down(client, fake_external):
    await client.get("/api/places", params={**AMS_CENTER, "radius": 1500})
    fake_external.pois_result = []
    # different rounded coordinates => a new cache key, so the provider is asked again
    r = await client.get("/api/places", params={"lat": 52.3712, "lng": 4.8952, "radius": 1500})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 6 and len(body["items"]) == 6
    assert fake_external.poi_calls == 2


async def test_places_validation(client):
    for params in (
        {"lng": 4.89},
        {"lat": 52.37},
        {**AMS_CENTER, "radius": 99},
        {**AMS_CENTER, "radius": 6001},
        {"lat": 91, "lng": 4.89},
        {"lat": 52.37, "lng": 181},
    ):
        assert (await client.get("/api/places", params=params)).status_code == 422, params
