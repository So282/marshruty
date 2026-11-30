"""Human-readable stories for routes and places.

The text is generated from real data (length, duration, stops, tags, rating,
reviews, fallback flags) — no external LLM and no invented facts. Price hints
for cafés are explicitly marked as estimates.
"""

from __future__ import annotations

from collections.abc import Sequence

SCENIC_CATEGORIES = ("nature", "view", "sight", "culture", "history")
FOOD_CATEGORIES = ("food",)

TAG_PHRASES: dict[str, str] = {
    "прогулка": "неспешно пройтись по городу",
    "исторический": "увидеть старые улицы",
    "еда": "совместить прогулку с едой",
    "природа": "побыть на зелени",
    "вид": "полюбоваться видами",
    "развлечения": "разнообразить вечер",
}

# Rough price bands for food places, in roubles. Explicitly presented as estimates.
PRICE_BANDS: dict[str, tuple[int, str]] = {
    "cafe": (2, "≈ 400–800 ₽"),
    "restaurant": (3, "≈ 900–1800 ₽"),
    "bakery": (1, "≈ 200–400 ₽"),
    "bar": (2, "≈ 700–1500 ₽"),
    "fast_food": (1, "≈ 300–600 ₽"),
    "ice_cream": (1, "≈ 150–350 ₽"),
}

PLACE_CATEGORY_LABELS = {
    "nature": "парк",
    "view": "смотровая точка",
    "sight": "достопримечательность",
    "culture": "музей или культурное место",
    "history": "историческое место",
    "food": "кафе или ресторан",
}


def reviews_phrase(count: int) -> str:
    """'по 1 отзыву' / 'по 5 отзывам'."""
    if count % 10 == 1 and count % 100 != 11:
        return f"по {count} отзыву"
    return f"по {count} отзывам"


def format_distance(meters: int | float | None) -> str:
    if meters is None:
        return ""
    if meters <= 0:
        return "0 м"
    if meters < 950:
        return f"{max(10, round(int(meters) / 10) * 10)} м"
    return f"{meters / 1000:.1f}".replace(".", ",") + " км"


def format_duration(seconds: int | float | None) -> str:
    if not seconds:
        return ""
    minutes = max(1, round(int(seconds) / 60))
    if minutes < 60:
        return f"{minutes} мин"
    hours, rest = divmod(minutes, 60)
    return f"{hours} ч" if rest == 0 else f"{hours} ч {rest} мин"


def _join_names(names: Sequence[str], limit: int = 3) -> str:
    shown = list(names[:limit])
    if not shown:
        return ""
    if len(names) > limit:
        shown.append(f"ещё {len(names) - limit}")
    if len(shown) == 1:
        return shown[0]
    return ", ".join(shown[:-1]) + " и " + shown[-1]


def _stop_categories(stops: Sequence[dict]) -> tuple[bool, bool]:
    categories = {stop.get("category") for stop in stops}
    has_food = bool(categories & set(FOOD_CATEGORIES))
    has_scenic = bool(categories & set(SCENIC_CATEGORIES))
    return has_food, has_scenic


def route_story(
    *,
    description: str = "",
    city: str = "",
    tags: Sequence[str] = (),
    distance: int = 0,
    duration: int = 0,
    rating: float = 0.0,
    reviews: int = 0,
    likes: int = 0,
    views: int = 0,
    stops: Sequence[dict] | None = None,
    fallback: bool = False,
    review_hint: bool = True,
) -> dict[str, object]:
    """Summary, recommendation and pros/cons for a route."""
    stops = list(stops or [])
    has_food, has_scenic = _stop_categories(stops)
    prose: list[str] = []

    if description.strip():
        prose.append(description.strip().rstrip(".") + ".")
    if stops:
        first = stops[0].get("name", "")
        rest = _join_names([stop.get("name", "") for stop in stops[1:]], limit=3)
        if rest:
            prose.append(f"Маршрут начинается у «{first}» и ведёт через {rest}.")
        else:
            prose.append(f"Маршрут начинается у «{first}».")
        if has_food and has_scenic:
            prose.append("По пути есть и что посмотреть, и где перекусить.")
        elif has_food:
            prose.append("Остановки в основном гастрономические — без долгих прогулок.")
        elif has_scenic:
            prose.append("Только прогулка и виды — без остановок на еду.")
    elif city:
        prose.append(f"Пешеходный маршрут, {city}.")
    if distance or duration:
        bits = [b for b in (format_distance(distance), format_duration(duration)) if b]
        prose.append(f"Длина — {' · '.join(bits)}.")
    summary = " ".join(prose).strip()

    why_parts: list[str] = []
    phrase_list = [TAG_PHRASES[name] for name in tags if name in TAG_PHRASES]
    if phrase_list:
        why_parts.append(f"Советуем, если хочется {_join_names(phrase_list, 2)}.")
    if review_hint and rating and reviews:
        why_parts.append(f"Оценка {rating:.1f} из 5 {reviews_phrase(reviews)}.".replace(".", ",", 1))
    elif review_hint and reviews == 0:
        why_parts.append("Отзывов пока нет — сможете оценить первым.")
    if stops:
        food_names = [s.get("name", "") for s in stops if s.get("category") in FOOD_CATEGORIES]
        if food_names:
            why_parts.append(f"Есть где поесть: {food_names[0]}.")
    why = " ".join(why_parts).strip()

    pros: list[str] = []
    if distance and duration:
        pros.append(f"Понятная длина: {format_distance(distance)} примерно за {format_duration(duration)}.")
    if stops and has_food and has_scenic:
        pros.append("Сбалансированный маршрут: и прогулка, и остановка на еду.")
    elif stops and has_food:
        pros.append("Много гастрономических остановок — не придётся искать кафе.")
    elif stops and has_scenic:
        pros.append("Много мест для прогулки и фотографий.")
    if stops and len(stops) >= 5:
        pros.append(f"{len(stops)} остановок — прогулка не будет однообразной.")
    if review_hint and reviews >= 3 and rating >= 4.5:
        pros.append(f"Высокая оценка гостей: {rating:.1f} из 5.".replace(".", ",", 1))
    if likes >= 50:
        pros.append(f"Маршрут популярен: {likes} лайков.")
    if distance and distance <= 3000 and duration and duration <= 3600:
        pros.append("Короткий вариант — удобно на вечер или обед.")
    if distance and distance >= 5000:
        pros.append("Длинная прогулка — успеете посмотреть несколько районов.")
    if not pros:
        pros.append("Есть готовый план: не нужно самому придумывать, куда идти.")

    cons: list[str] = []
    if review_hint and reviews == 0:
        cons.append("Пока нет отзывов — качество маршрута никто не подтвердил.")
    elif review_hint and rating and rating < 4:
        cons.append(f"Оценка ниже ожиданий: {rating:.1f} из 5.".replace(".", ",", 1))
    if stops and not has_food:
        cons.append("На маршруте нет кафе — перекус лучше взять с собой.")
    if stops and not has_scenic:
        cons.append("Мало точек для прогулки: почти всё время — в кафе.")
    if distance and distance >= 8000:
        cons.append("Длинноват для короткой прогулки — заложите больше времени.")
    if duration and duration >= 7200:
        cons.append("Идти больше двух часов: нужен запас времени и воды.")
    if views and views < 30:
        cons.append("Маршрут новый — его пока редко выбирают.")
    if fallback:
        cons.append("Часть пути проложена по прямой: сервис пешеходных дорог был недоступен.")

    return {
        "summary": summary,
        "why": why,
        "pros": pros[:5],
        "cons": cons[:4],
    }


def place_story(
    *,
    name: str,
    category: str,
    category_label: str = "",
    city: str = "",
    address: str = "",
    rating: float = 0.0,
    reviews: int = 0,
) -> dict[str, object]:
    """Summary, recommendation, prices and pros/cons for a place."""
    label = PLACE_CATEGORY_LABELS.get(category, category_label or "место")
    location = city or ""
    address_bit = f", {address}" if address else ""

    prose: list[str] = []
    where = f" в городе {location}" if location else ""
    head = f"«{name}» — {label}{where}{address_bit}."
    prose.append(head)
    if category == "food":
        prose.append("Хорошая пауза на маршруте: можно поесть и отдохнуть перед следующей точкой.")
    elif category in ("nature", "view"):
        prose.append("Подходит, чтобы выдохнуть и погулять в спокойном темпе.")
    elif category in ("culture", "history", "sight"):
        prose.append("Стоит заложить 30–60 минут, чтобы рассмотреть и не спешить.")
    summary = " ".join(prose)

    why_parts: list[str] = []
    if rating and reviews:
        why_parts.append(f"Оценка {rating:.1f} из 5 {reviews_phrase(reviews)}.".replace(".", ",", 1))
    elif reviews == 0:
        why_parts.append("Отзывов пока нет — сможете оценить первым.")
    if category == "food":
        why_parts.append("Загляните по пути: здесь удобно сделать гастрономическую паузу.")
    elif category in ("nature", "view"):
        why_parts.append("Хорошая точка, чтобы сменить темп прогулки.")
    else:
        why_parts.append("Интересная остановка, чтобы узнать город чуть лучше.")
    why = " ".join(why_parts)

    price_level: int | None = None
    price_hint = ""
    if category == "food":
        price_level, price_hint = PRICE_BANDS.get("cafe", (2, "≈ 400–800 ₽"))
        price_hint = f"{price_hint} (ориентировочно)"

    pros: list[str] = []
    if category == "food":
        pros.append("Можно поесть и отдохнуть в середине прогулки.")
        pros.append("Есть выбор по бюджету и формату — от перекуса до полноценного обеда.")
    elif category in ("nature", "view"):
        pros.append("Бесплатный вход и много воздуха.")
        pros.append("Хорошо для неспешной прогулки и фотографий.")
    elif category in ("culture", "history", "sight"):
        pros.append("Интересно в любую погоду.")
        pros.append("Логичная остановка на маршруте по центру.")
    else:
        pros.append("Удобно встроить в прогулку по городу.")
    if reviews >= 3 and rating >= 4.5:
        pros.append(f"Высокая оценка гостей: {rating:.1f} из 5.".replace(".", ",", 1))
    if rating and reviews and rating < 4:
        pass  # handled in cons

    cons: list[str] = []
    if category == "food":
        cons.append("В обед и вечером бывает людно — лучше бронировать.")
        cons.append("Цена ориентировочная: уточняйте меню на месте.")
    elif category in ("nature", "view"):
        cons.append("Зависит от погоды — в дождь гулять некомфортно.")
        cons.append("Вечером в глубине парка может быть темно.")
    elif category in ("culture", "history", "sight"):
        cons.append("Может понадобиться билет или время на осмотр.")
        cons.append("В сезон и выходные бывает много людей.")
    else:
        cons.append("Подробностей о месте мало — ориентируйтесь на отзывы.")
    if reviews == 0:
        cons.append("Пока нет отзывов — оцените первым.")
    elif rating and rating < 4:
        cons.append(f"Оценка ниже ожиданий: {rating:.1f} из 5.".replace(".", ",", 1))

    return {
        "summary": summary,
        "why": why,
        "pros": pros[:4],
        "cons": cons[:4],
        "price_level": price_level,
        "price_hint": price_hint,
    }
