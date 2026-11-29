from sqlalchemy import func, select

from app.db.models import PlaceReview
from tests.helpers import AMS_CENTER


async def first_place(client):
    r = await client.get("/api/places", params={**AMS_CENTER, "radius": 1500})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items
    return items[0]


async def place_detail(client, place_id):
    return (await client.get(f"/api/places/{place_id}")).json()


async def test_place_detail_and_empty_reviews(client):
    place = await first_place(client)
    detail = await place_detail(client, place["id"])
    assert detail["id"] == place["id"]
    assert detail["external_id"].startswith(("node/", "way/", "n/"))
    assert (detail["rating_avg"], detail["reviews_count"]) == (0.0, 0)

    listing = (await client.get(f"/api/places/{place['id']}/reviews")).json()
    assert listing["total"] == 0 and listing["items"] == []
    assert listing["summary"] == {
        "average": 0.0,
        "count": 0,
        "distribution": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
    }
    assert listing["my_review"] is None
    assert (await client.get("/api/places/999999")).status_code == 404
    assert (await client.get("/api/places/999999/reviews")).status_code == 404


async def test_create_place_review_updates_rating(client, alice, bob):
    place = await first_place(client)
    url = f"/api/places/{place['id']}/reviews"

    r = await client.post(url, json={"rating": 5, "text": "  Lovely park  "}, headers=bob.headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["place_id"] == place["id"] and body["rating"] == 5
    assert body["text"] == "Lovely park"
    assert body["user"] == {"id": bob.id, "username": "bob", "avatar_url": ""}
    assert body["is_mine"] is True

    detail = await place_detail(client, place["id"])
    assert (detail["rating_avg"], detail["reviews_count"]) == (5.0, 1)

    second = await client.post(url, json={"rating": 3, "text": "ok"}, headers=alice.headers)
    assert second.status_code == 201
    detail = await place_detail(client, place["id"])
    assert (detail["rating_avg"], detail["reviews_count"]) == (4.0, 2)

    listing = (await client.get(url)).json()
    assert listing["total"] == 2
    assert listing["summary"] == {
        "average": 4.0,
        "count": 2,
        "distribution": {"1": 0, "2": 0, "3": 1, "4": 0, "5": 1},
    }
    assert [item["text"] for item in listing["items"]] == ["ok", "Lovely park"]
    assert listing["my_review"] is None

    mine = (await client.get(url, headers=bob.headers)).json()
    assert mine["my_review"]["rating"] == 5 and mine["my_review"]["is_mine"] is True

    duplicate = await client.post(url, json={"rating": 1}, headers=bob.headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "review_exists"


async def test_place_review_validation_and_auth(client, bob):
    place = await first_place(client)
    url = f"/api/places/{place['id']}/reviews"
    assert (await client.post(url, json={"rating": 5})).status_code == 401
    for bad in ({"rating": 0}, {"rating": 6}, {"rating": 5, "text": "x" * 2001}, {}):
        assert (await client.post(url, json=bad, headers=bob.headers)).status_code == 422, bad


async def test_place_review_update_delete_and_moderation(client, alice, bob, admin):
    place = await first_place(client)
    url = f"/api/places/{place['id']}/reviews"
    created = await client.post(url, json={"rating": 2, "text": "meh"}, headers=bob.headers)
    assert created.status_code == 201
    review_id = created.json()["id"]
    review_url = f"/api/place-reviews/{review_id}"

    assert (await client.put(review_url, json={"rating": 1})).status_code == 401
    assert (await client.put(review_url, json={"rating": 1}, headers=alice.headers)).status_code == 403
    assert (await client.delete(review_url, headers=alice.headers)).status_code == 403

    updated = await client.put(review_url, json={"rating": 4, "text": "better"}, headers=bob.headers)
    assert updated.status_code == 200
    assert updated.json()["rating"] == 4
    assert (await place_detail(client, place["id"]))["rating_avg"] == 4.0

    # a regular user cannot hide someone else's review
    ignored = await client.put(review_url, json={"is_hidden": True}, headers=alice.headers)
    assert ignored.status_code == 403

    hidden = await client.put(review_url, json={"is_hidden": True}, headers=admin.headers)
    assert hidden.status_code == 200 and hidden.json()["is_hidden"] is True
    assert (await client.get(url)).json()["total"] == 0
    assert (await place_detail(client, place["id"]))["reviews_count"] == 0

    assert (await client.delete(review_url, headers=bob.headers)).status_code == 204
    assert (await client.get(f"/api/places/{place['id']}/reviews")).json()["total"] == 0
