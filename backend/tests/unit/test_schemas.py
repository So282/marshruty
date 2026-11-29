import pytest
from pydantic import ValidationError

from app.schemas.auth import RegisterRequest
from app.schemas.reviews import ReviewCreate, ReviewUpdate
from app.schemas.routes import BuildRouteRequest, RouteCreate, RouteUpdate, SuggestRequest
from app.schemas.tags import TagCreate
from app.schemas.users import UserUpdate

OK = {"email": "User@Example.com", "username": "walker_1", "password": "Passw0rd!x"}


def test_register_normalizes_email_and_phone():
    req = RegisterRequest(**OK, phone="+31 (6) 1234-5678")
    assert req.email == "user@example.com"
    assert req.phone == "+31612345678"


@pytest.mark.parametrize(
    "override",
    [
        {"password": "short1"},
        {"password": "onlyletters"},
        {"password": "12345678"},
        {"password": "a1" * 40},  # > 72 bytes: bcrypt would silently truncate
        {"username": "ab"},
        {"username": "has space"},
        {"username": "x" * 31},
        {"email": "not-an-email"},
        {"phone": "abc"},
    ],
)
def test_register_rejects_invalid_input(override):
    with pytest.raises(ValidationError):
        RegisterRequest(**{**OK, **override})


def test_unicode_usernames_are_allowed():
    assert RegisterRequest(**{**OK, "username": "Иван_1"}).username == "Иван_1"


def test_user_update_requires_a_field_and_forbids_null_username():
    with pytest.raises(ValidationError):
        UserUpdate()
    with pytest.raises(ValidationError):
        UserUpdate(username=None)
    update = UserUpdate(phone="")
    assert update.phone is None and "phone" in update.model_fields_set


def test_waypoint_bounds_and_counts():
    ok = {"lat": 52.0, "lng": 4.0}
    assert len(BuildRouteRequest(waypoints=[ok, ok]).waypoints) == 2
    with pytest.raises(ValidationError):
        BuildRouteRequest(waypoints=[ok])
    with pytest.raises(ValidationError):
        BuildRouteRequest(waypoints=[ok] * 26)
    for bad in ({"lat": 91, "lng": 0}, {"lat": 0, "lng": 181}, {"lat": float("nan"), "lng": 0}):
        with pytest.raises(ValidationError):
            BuildRouteRequest(waypoints=[ok, bad])


def test_route_create_validation():
    wp = [{"lat": 52.0, "lng": 4.0}, {"lat": 52.1, "lng": 4.1}]
    assert RouteCreate(name="  Walk  ", waypoints=wp).name == "Walk"
    with pytest.raises(ValidationError):
        RouteCreate(name="   ", waypoints=wp)
    with pytest.raises(ValidationError):
        RouteCreate(name="x", waypoints=wp, tag_ids=list(range(11)))


def test_route_update_rejects_empty_and_null_fields():
    with pytest.raises(ValidationError):
        RouteUpdate()
    with pytest.raises(ValidationError):
        RouteUpdate(name=None)
    assert RouteUpdate(is_public=False).is_public is False


def test_tag_color_validation():
    assert TagCreate(name="x").color == "#2a7fff"
    with pytest.raises(ValidationError):
        TagCreate(name="x", color="red")


def test_review_create_strips_text_and_bounds_rating():
    review = ReviewCreate(rating=4, text="  Nice walk  ")
    assert review.text == "Nice walk"
    assert ReviewCreate(rating=1, text="").text == ""
    for rating in (0, 6, -1):
        with pytest.raises(ValidationError):
            ReviewCreate(rating=rating)
    with pytest.raises(ValidationError):
        ReviewCreate(rating=5, text="x" * 2001)


def test_review_update_requires_at_least_one_field():
    with pytest.raises(ValidationError):
        ReviewUpdate()
    assert ReviewUpdate(is_hidden=True).is_hidden is True
    assert ReviewUpdate(rating=5).rating == 5
    assert ReviewUpdate(text="  ok  ").text == "ok"


def test_suggest_request_bounds_and_mood():
    ok = SuggestRequest(lat=52.37, lng=4.89)
    assert ok.radius == 1500 and ok.duration_min == 60 and ok.mood == "calm"
    for bad in (
        {"lat": 91, "lng": 4.89},
        {"lat": 52.37, "lng": 181},
        {"lat": 52.37, "lng": 4.89, "radius": 100},
        {"lat": 52.37, "lng": 4.89, "radius": 6001},
        {"lat": 52.37, "lng": 4.89, "duration_min": 10},
        {"lat": 52.37, "lng": 4.89, "mood": "party"},
        {"lat": 52.37, "lng": 4.89, "categories": ["a"] * 7},
    ):
        with pytest.raises(ValidationError):
            SuggestRequest(**bad)
