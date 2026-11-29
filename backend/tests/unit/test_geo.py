from datetime import date

import pytest

from app.core.geo import (
    bounds_of,
    bucket_start,
    coords_from_geojson,
    haversine_m,
    interpolate_straight,
    iter_buckets,
    order_points_nearest,
    path_length_m,
    simplify_coords,
    to_geojson,
)


def test_haversine_known_distance():
    # 0.01 degrees of longitude at 52.37N is ~679 m
    assert haversine_m((4.89, 52.37), (4.90, 52.37)) == pytest.approx(679, abs=3)
    assert haversine_m((4.89, 52.37), (4.89, 52.37)) == 0


def test_path_length_is_sum_of_segments():
    pts = [(4.89, 52.37), (4.90, 52.37), (4.90, 52.38)]
    assert path_length_m(pts) == pytest.approx(
        haversine_m(pts[0], pts[1]) + haversine_m(pts[1], pts[2])
    )


def test_to_geojson_uses_lng_lat_order_and_rounds():
    geometry = to_geojson([(4.89521234, 52.37019999), (4.9, 52.38)])
    assert geometry["type"] == "LineString"
    assert geometry["coordinates"] == [[4.895212, 52.3702], [4.9, 52.38]]


def test_coords_from_geojson_accepts_string_and_dict():
    geometry = {"type": "LineString", "coordinates": [[4.89, 52.37], [4.9, 52.38]]}
    assert coords_from_geojson(geometry) == [(4.89, 52.37), (4.9, 52.38)]
    import json

    assert coords_from_geojson(json.dumps(geometry)) == [(4.89, 52.37), (4.9, 52.38)]
    assert coords_from_geojson({"type": "LineString", "coordinates": []}) == []


def test_bounds_of_returns_bbox_and_centroid():
    bounds = bounds_of([(4.89, 52.37), (4.90, 52.38), (4.91, 52.36)])
    assert bounds == {
        "center_lat": pytest.approx(52.37),
        "center_lng": pytest.approx(4.90),
        "bbox_min_lat": pytest.approx(52.36),
        "bbox_min_lng": pytest.approx(4.89),
        "bbox_max_lat": pytest.approx(52.38),
        "bbox_max_lng": pytest.approx(4.91),
    }


def test_bounds_of_empty_is_all_zeroes():
    assert set(bounds_of([]).values()) == {0.0}


def test_simplify_drops_collinear_points_and_keeps_corners():
    line = [(0, 0), (1, 0.00001), (2, 0), (3, 5), (4, 0)]
    assert simplify_coords(line, 0.001) == [(0, 0), (2, 0), (3, 5), (4, 0)]


def test_simplify_keeps_endpoints_and_handles_short_lines():
    assert simplify_coords([(0, 0), (1, 1)], 10) == [(0, 0), (1, 1)]
    assert simplify_coords([(0, 0), (0.1, 0.0), (1, 0)], 10) == [(0, 0), (1, 0)]
    assert simplify_coords([(0, 0), (0.5, 0.2), (1, 0)], 0) == [(0, 0), (0.5, 0.2), (1, 0)]


def test_order_points_nearest_is_greedy_from_the_start():
    start = (0.0, 0.0)
    points = [(0.01, 0.0), (0.03, 0.0), (0.02, 0.0)]
    assert order_points_nearest(start, points) == [(0.01, 0.0), (0.02, 0.0), (0.03, 0.0)]


def test_interpolate_straight_includes_both_ends():
    segment = interpolate_straight((0.0, 0.0), (0.1, 0.1), steps=4)
    assert len(segment) == 5
    assert segment[0] == (0.0, 0.0) and segment[-1] == (0.1, 0.1)


@pytest.mark.parametrize(
    ("day", "granularity", "expected"),
    [
        (date(2026, 10, 28), "day", date(2026, 10, 28)),
        (date(2026, 10, 28), "week", date(2026, 10, 26)),  # Monday
        (date(2026, 10, 26), "week", date(2026, 10, 26)),
        (date(2026, 10, 28), "month", date(2026, 10, 1)),
    ],
)
def test_bucket_start(day, granularity, expected):
    assert bucket_start(day, granularity) == expected


def test_bucket_start_rejects_unknown_granularity():
    with pytest.raises(ValueError):
        bucket_start(date(2026, 1, 1), "year")


def test_iter_buckets_days_weeks_months():
    assert len(iter_buckets(date(2026, 10, 1), date(2026, 10, 30), "day")) == 30
    weeks = iter_buckets(date(2026, 10, 1), date(2026, 10, 30), "week")
    assert weeks[0] == date(2026, 9, 28) and weeks[-1] == date(2026, 10, 26) and len(weeks) == 5
    months = iter_buckets(date(2026, 11, 15), date(2027, 2, 3), "month")
    assert months == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)]
