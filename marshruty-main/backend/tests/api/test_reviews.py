from sqlalchemy import func, select

from app.db.models import Review
from tests.helpers import create_review, create_route


async def route_detail(client, route_id):
    return (await client.get(f"/api/routes/{route_id}")).json()


async def test_create_and_list_reviews_updates_rating(client, alice, bob):
    route = await create_route(client, alice)
    r = await client.post(
        f"/api/routes/{route['id']}/reviews",
        json={"rating": 5, "text": "  Great walk  "},
        headers=bob.headers,
    )
    assert r.status_code == 201
    body = r.json()
    assert body["route_id"] == route["id"] and body["rating"] == 5
    assert body["text"] == "Great walk"
    assert body["user"] == {"id": bob.id, "username": "bob", "avatar_url": ""}
    assert body["is_mine"] is True  # the response is rendered for its author

    detail = await route_detail(client, route["id"])
    assert (detail["rating_avg"], detail["reviews_count"]) == (5.0, 1)

    await create_review(client, alice, route["id"], rating=3, text="ok")
    detail = await route_detail(client, route["id"])
    assert (detail["rating_avg"], detail["reviews_count"]) == (4.0, 2)

    listing = (await client.get(f"/api/routes/{route['id']}/reviews")).json()
    assert listing["total"] == 2 and len(listing["items"]) == 2
    assert listing["summary"] == {
        "average": 4.0,
        "count": 2,
        "distribution": {"1": 0, "2": 0, "3": 1, "4": 0, "5": 1},
    }
    assert listing["my_review"] is None
    assert [item["text"] for item in listing["items"]] == ["ok", "Great walk"]  # newest first

    mine = (await client.get(f"/api/routes/{route['id']}/reviews", headers=bob.headers)).json()
    assert mine["my_review"]["rating"] == 5 and mine["my_review"]["is_mine"] is True


async def test_review_validation_auth_and_visibility(client, alice, bob):
    route = await create_route(client, alice)
    url = f"/api/routes/{route['id']}/reviews"
    assert (await client.post(url, json={"rating": 5})).status_code == 401
    for bad in ({"rating": 0}, {"rating": 6}, {"rating": 5, "text": "x" * 2001}, {}):
        assert (await client.post(url, json=bad, headers=bob.headers)).status_code == 422, bad
    assert (await client.post("/api/routes/99999/reviews", json={"rating": 5}, headers=bob.headers)).status_code == 404

    private = await create_route(client, alice, is_public=False)
    assert (
        await client.post(
            f"/api/routes/{private['id']}/reviews", json={"rating": 5}, headers=bob.headers
        )
    ).status_code == 404
    assert (await client.get(f"/api/routes/{private['id']}/reviews", headers=bob.headers)).status_code == 404

    empty = await client.post(url, json={"rating": 4, "text": ""}, headers=bob.headers)
    assert empty.status_code == 201 and empty.json()["text"] == ""


async def test_review_update_delete_and_ownership(client, alice, bob):
    route = await create_route(client, alice)
    review = await create_review(client, bob, route["id"], rating=5, text="fine")

    duplicate = await client.post(
        f"/api/routes/{route['id']}/reviews", json={"rating": 3}, headers=bob.headers
    )
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "review_exists"

    url = f"/api/reviews/{review['id']}"
    assert (await client.put(url, json={"rating": 1})).status_code == 401
    assert (await client.put(url, json={"rating": 1}, headers=alice.headers)).status_code == 403
    assert (await client.delete(url, headers=alice.headers)).status_code == 403
    updated = await client.put(
        url, json={"rating": 1, "text": "changed"}, headers=bob.headers
    )
    assert updated.status_code == 200
    assert updated.json()["rating"] == 1 and updated.json()["text"] == "changed"
    assert (await route_detail(client, route["id"]))["rating_avg"] == 1.0

    assert (await client.put(url, json={}, headers=bob.headers)).status_code == 422
    assert (await client.put("/api/reviews/99999", json={"rating": 2}, headers=bob.headers)).status_code == 404
    assert (await client.delete(url, headers=bob.headers)).status_code == 204
    detail = await route_detail(client, route["id"])
    assert (detail["rating_avg"], detail["reviews_count"]) == (0.0, 0)
    assert (await client.delete(url, headers=bob.headers)).status_code == 404


async def test_moderation_hides_review_from_list_and_rating(client, alice, bob, manager, admin):
    route = await create_route(client, alice)
    bob_review = await create_review(client, bob, route["id"], rating=5, text="spam")
    await create_review(client, alice, route["id"], rating=1, text="meh")

    staff_view = (await client.get(f"/api/routes/{route['id']}/reviews", headers=manager.headers)).json()
    assert staff_view["total"] == 2

    r = await client.put(
        f"/api/reviews/{bob_review['id']}", json={"is_hidden": True}, headers=manager.headers
    )
    assert r.status_code == 200

    public_view = (await client.get(f"/api/routes/{route['id']}/reviews")).json()
    assert public_view["total"] == 1
    assert public_view["items"][0]["rating"] == 1
    assert public_view["summary"]["count"] == 1 and public_view["summary"]["average"] == 1.0
    assert (await route_detail(client, route["id"]))["rating_avg"] == 1.0

    staff_view = (await client.get(f"/api/routes/{route['id']}/reviews", headers=manager.headers)).json()
    assert staff_view["total"] == 2  # moderators still see hidden reviews

    unhide = await client.put(
        f"/api/reviews/{bob_review['id']}", json={"is_hidden": False}, headers=admin.headers
    )
    assert unhide.status_code == 200
    assert (await client.get(f"/api/routes/{route['id']}/reviews")).json()["total"] == 2
    assert (await route_detail(client, route["id"]))["rating_avg"] == 3.0


async def test_staff_cannot_rewrite_someone_elses_opinion(client, alice, bob, manager):
    route = await create_route(client, alice)
    review = await create_review(client, bob, route["id"], rating=5, text="fine")
    url = f"/api/reviews/{review['id']}"
    for payload in ({"rating": 1}, {"text": "rewritten"}, {"is_hidden": True, "text": "rewritten"}):
        r = await client.put(url, json=payload, headers=manager.headers)
        assert r.status_code == 403 and r.json()["error"]["code"] == "not_review_owner", payload


async def test_regular_users_cannot_hide_their_own_review(client, alice, bob):
    route = await create_route(client, alice)
    review = await create_review(client, bob, route["id"], rating=5)
    r = await client.put(
        f"/api/reviews/{review['id']}", json={"is_hidden": True}, headers=bob.headers
    )
    assert r.status_code == 200
    # the flag is silently ignored for non-staff reviewers
    assert (await client.get(f"/api/routes/{route['id']}/reviews")).json()["total"] == 1
    assert (await route_detail(client, route["id"]))["reviews_count"] == 1


async def test_review_sorting_and_pagination(client, alice, bob, manager, admin):
    route = await create_route(client, alice)
    await create_review(client, bob, route["id"], rating=1, text="low")
    await create_review(client, manager, route["id"], rating=3, text="mid")
    await create_review(client, admin, route["id"], rating=5, text="high")

    by_rating = await client.get(f"/api/routes/{route['id']}/reviews", params={"sort": "rating"})
    assert [i["rating"] for i in by_rating.json()["items"]] == [5, 3, 1]

    first = await client.get(
        f"/api/routes/{route['id']}/reviews", params={"limit": 2, "page": 1, "sort": "rating"}
    )
    second = await client.get(
        f"/api/routes/{route['id']}/reviews", params={"limit": 2, "page": 2, "sort": "rating"}
    )
    assert first.json()["pages"] == 2 and len(first.json()["items"]) == 2
    assert [i["rating"] for i in second.json()["items"]] == [1]
    assert (
        await client.get(
            f"/api/routes/{route['id']}/reviews", params={"sort": "bogus"}
        )
    ).status_code == 422


async def test_reviews_of_hidden_routes_are_private(app, client, alice, bob, admin):
    route = await create_route(client, alice)
    await create_review(client, bob, route["id"], rating=4)
    await client.put(
        f"/api/admin/routes/{route['id']}/visibility", json={"is_hidden": True}, headers=admin.headers
    )
    assert (await client.get(f"/api/routes/{route['id']}/reviews")).status_code == 404
    assert (await client.get(f"/api/routes/{route['id']}/reviews", headers=alice.headers)).status_code == 200


async def test_deleting_a_route_cascades_reviews(app, client, alice, bob):
    route = await create_route(client, alice)
    await create_review(client, bob, route["id"], rating=4)
    assert (
        await client.delete(f"/api/routes/{route['id']}", headers=alice.headers)
    ).status_code == 204
    async with app.state.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Review)) == 0
