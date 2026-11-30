from app.services.story import (
    format_distance,
    format_duration,
    place_story,
    route_story,
)


def test_format_helpers():
    assert format_distance(400) == "400 м"
    assert format_distance(2500) == "2,5 км"
    assert format_duration(1800) == "30 мин"
    assert format_duration(5400) == "1 ч 30 мин"
    assert format_duration(3600) == "1 ч"
    assert format_distance(0) == "0 м"


def test_route_story_with_balanced_stops():
    stops = [
        {"name": "Парк", "category": "nature"},
        {"name": "Кафе", "category": "food"},
        {"name": "Музей", "category": "culture"},
    ]
    story = route_story(
        description="Тихая прогулка",
        city="Казань",
        tags=["прогулка", "еда"],
        distance=2400,
        duration=2700,
        rating=4.8,
        reviews=12,
        likes=80,
        views=300,
        stops=stops,
    )
    assert "Тихая прогулка" in story["summary"]
    assert "Парк" in story["summary"] and "Кафе" in story["summary"]
    assert "2,4 км" in story["summary"]
    assert "Советуем" in story["why"]
    assert "4,8" in story["why"]
    assert any("Сбалансированный" in item for item in story["pros"])
    assert any("Высокая оценка" in item for item in story["pros"])
    assert story["cons"] == [] or all(isinstance(item, str) for item in story["cons"])


def test_route_story_without_food_has_a_con():
    stops = [
        {"name": "Парк", "category": "nature"},
        {"name": "Набережная", "category": "view"},
    ]
    story = route_story(stops=stops, distance=1500, duration=1800)
    assert any("нет кафе" in item.lower() for item in story["cons"])
    assert "Отзывов пока нет" in story["why"]


def test_route_story_fallback_and_review_hint():
    story = route_story(stops=[{"name": "Музей", "category": "culture"}], fallback=True)
    assert any("по прямой" in item for item in story["cons"])

    suggestion = route_story(
        stops=[{"name": "Музей", "category": "culture"}],
        distance=1200,
        duration=1500,
        review_hint=False,
    )
    assert "Отзывов" not in suggestion["why"]
    assert all("отзыв" not in item.lower() for item in suggestion["cons"])


def test_place_story_food_has_prices():
    story = place_story(
        name="Кофейня",
        category="food",
        category_label="еда",
        city="Москва",
        address="ул. Тверская, 1",
        rating=4.6,
        reviews=8,
    )
    assert "Кофейня" in story["summary"] and "Москва" in story["summary"]
    assert "₽" in story["price_hint"]
    assert "ориентировочно" in story["price_hint"].lower()
    assert story["price_level"] in (1, 2, 3)
    assert any("перекус" in item.lower() or "поесть" in item.lower() for item in story["pros"])
    assert any("Цена ориентировочная" in item for item in story["cons"])


def test_place_story_park_has_no_price():
    story = place_story(
        name="Парк Горького",
        category="nature",
        category_label="природа",
        city="Москва",
    )
    assert story["price_hint"] == "" and story["price_level"] is None
    assert "бесплатный" in " ".join(story["pros"]).lower()
    assert any("погод" in item.lower() for item in story["cons"])


def test_place_story_low_rating_is_a_con():
    story = place_story(
        name="Кафе",
        category="food",
        city="Омск",
        rating=3.2,
        reviews=5,
    )
    assert any("ниже ожиданий" in item for item in story["cons"])
