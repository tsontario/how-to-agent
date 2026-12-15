"""R-029 to R-034: Series."""

import pytest

from helpers import ID, at, ok, refused, spans
from medium import book, change, full, listed, move, repeat, room, series_view, someone, together


@pytest.mark.req("R-029")
def test_a_daily_series_repeats_the_interval_each_day(api):
    resource = room(api)
    series = ok(repeat(api, resource, user="ana", title="  Stand-up ", start=at(9), end=at(9, 30), repeat="daily", count=4), 201)
    assert ID.match(series["id"])
    assert {key: series[key] for key in ("resource_id", "user_id", "repeat", "count")} == {
        "resource_id": resource["id"], "user_id": "ana", "repeat": "daily", "count": 4}
    bookings = series_view(series)["bookings"]
    assert len({booking["id"] for booking in bookings}) == 4
    for day, booking in enumerate(bookings):
        assert booking == {"id": booking["id"], "resource_id": resource["id"], "user_id": "ana", "title": "Stand-up",
                           "start": at(9, day=day), "end": at(9, 30, day=day), "status": "active", "series_id": series["id"]}
    assert listed(api, resource) == bookings


@pytest.mark.req("R-029")
def test_a_weekly_series_repeats_the_interval_each_week(api):
    resource = room(api)
    series = ok(repeat(api, resource, start=at(22), end=at(2, day=1), repeat="weekly", count=3), 201)
    assert [(booking["start"], booking["end"]) for booking in series["bookings"]] == [
        (at(22, day=7 * week), at(2, day=7 * week + 1)) for week in range(3)]
    assert api.free(resource, at(0, day=7), at(0, day=9)) == spans((at(0, day=7), at(22, day=7)), (at(2, day=8), at(0, day=9)))


@pytest.mark.req("R-029")
@pytest.mark.parametrize("count", [2, 30])
def test_a_series_can_have_from_2_to_30_bookings(api, count):
    series = ok(repeat(api, room(api), repeat="daily", count=count), 201)
    assert series["count"] == count and len(series["bookings"]) == count


BAD_REPEATS = {
    "monthly": {"repeat": "monthly"}, "upper case": {"repeat": "Daily"}, "empty": {"repeat": ""},
    "one booking": {"count": 1}, "no bookings": {"count": 0}, "31 bookings": {"count": 31},
    "a negative count": {"count": -3}, "a fraction": {"count": 2.5},
}


@pytest.mark.req("R-029")
@pytest.mark.parametrize("fields", BAD_REPEATS.values(), ids=BAD_REPEATS.keys())
def test_a_bad_repeat_or_count_is_refused(api, fields):
    resource = room(api)
    refused(repeat(api, resource, **fields), 422, "invalid_repeat")
    assert listed(api, resource) == []


@pytest.mark.req("R-016", "R-029")
def test_a_series_request_must_have_the_right_shape(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/series"
    whole = {"title": "Stand-up", "start": at(9), "end": at(10), "repeat": "daily", "count": 3}
    for missing in whole:
        refused(api.post(path, user="ana", json={key: value for key, value in whole.items() if key != missing}), 400, "invalid_request")
    for key, value in (("count", "3"), ("count", True), ("repeat", 7), ("title", 5), ("start", None)):
        refused(api.post(path, user="ana", json={**whole, key: value}), 400, "invalid_request")
    refused(api.post(path, user="ana", json=[whole]), 400, "invalid_request")
    assert listed(api, resource) == []


@pytest.mark.req("R-015", "R-016", "R-029")
def test_a_series_is_created_for_a_user_on_a_resource_that_exists(api):
    resource = room(api)
    refused(repeat(api, resource, user=None), 401, "user_required")
    refused(repeat(api, resource, user=""), 401, "user_required")
    refused(repeat(api, {"id": "no-such-resource"}), 404, "not_found")
    refused(repeat(api, {"id": "no-such-resource"}, user=None), 401, "user_required")
    assert listed(api, resource) == []


@pytest.mark.req("R-029")
def test_a_series_follows_the_rules_for_a_title_and_an_interval(api):
    resource = room(api)
    refused(repeat(api, resource, title="   "), 422, "invalid_title")
    refused(repeat(api, resource, title="t" * 201), 422, "invalid_title")
    refused(repeat(api, resource, start="tomorrow"), 422, "invalid_time")
    refused(repeat(api, resource, start=at(9, 5)), 422, "invalid_interval")
    refused(repeat(api, resource, start=at(9), end=at(17, 15)), 422, "invalid_interval")
    refused(repeat(api, resource, start=at(9, day=-31), end=at(10, day=-31), count=30), 422, "in_the_past")
    assert listed(api, resource) == []


@pytest.mark.req("R-030")
@pytest.mark.parametrize("day", [0, 2, 4], ids=["first", "middle", "last"])
def test_a_series_with_one_conflict_is_not_created_at_all(api, day):
    resource = room(api)
    taken = full(ok(book(api, resource, at(9, 30, day=day), at(11, day=day), user="ben"), 201))
    refused(repeat(api, resource, start=at(9), end=at(10), count=5), 409, "conflict")
    assert listed(api, resource) == [taken]
    assert ok(repeat(api, resource, start=at(11), end=at(12), count=5), 201)["count"] == 5


@pytest.mark.req("R-030")
def test_a_series_outside_the_hours_is_not_created(api):
    resource = room(api, opens="08:00", closes="18:00")
    refused(repeat(api, resource, start=at(17), end=at(19)), 422, "outside_hours")
    assert listed(api, resource) == []


@pytest.mark.req("R-025", "R-030")
def test_a_series_that_would_pass_the_limit_on_any_day_is_not_created(api):
    resource = room(api, daily_limit=1)
    held = full(ok(book(api, resource, at(14, day=3), at(15, day=3)), 201))
    refused(repeat(api, resource, count=5), 409, "limit_reached")
    assert listed(api, resource) == [held]
    assert ok(repeat(api, resource, count=3), 201)["count"] == 3
    refused(book(api, resource, at(14, day=1), at(15, day=1)), 409, "limit_reached")


@pytest.mark.req("R-016", "R-030")
def test_the_code_for_a_refused_series_follows_the_listed_order(api):
    resource = room(api, daily_limit=1)
    ok(book(api, resource, at(14), at(15)), 201)
    ok(book(api, resource, at(9, day=2), at(10, day=2), user="ben"), 201)
    refused(repeat(api, resource, count=4), 409, "conflict")
    timed = room(api, opens="08:00", closes="18:00")
    ok(book(api, timed, at(17, day=1), at(18, day=1), user="ben"), 201)
    refused(repeat(api, timed, start=at(17), end=at(19)), 422, "outside_hours")
    assert len(listed(api, resource)) == 2 and len(listed(api, timed)) == 1


@pytest.mark.req("R-031")
def test_series_requested_together_are_each_created_whole_or_not_at_all(api):
    for attempt in range(4):
        resource = room(api)
        # Series n covers days n to n + 4, so every one of them covers day 4.
        calls = [lambda n=n: repeat(api, resource, user=f"user-{n}", start=at(9, day=n), end=at(10, day=n), count=5) for n in range(5)]
        calls += [lambda: book(api, resource, at(9, 30, day=4), at(10, 30, day=4), user="single")] * 3
        responses = together(calls)
        assert sorted(response.status_code for response in responses) == [201] + [409] * 7
        won = next(response for response in responses if response.status_code == 201).json()
        held = listed(api, resource)
        if "bookings" in won:
            assert held == series_view(won)["bookings"]
        else:
            assert held == [full(won)]


@pytest.mark.req("R-026", "R-031")
def test_the_limit_holds_when_series_arrive_together(api):
    resource, user = room(api, daily_limit=1), someone()
    calls = [lambda n=n: repeat(api, resource, user=user, start=at(8 + n, day=n % 3), end=at(9 + n, day=n % 3), count=4) for n in range(9)]
    responses = together(calls)
    assert sorted(response.status_code for response in responses) == [201] + [409] * 8
    assert len(listed(api, resource)) == 4


@pytest.mark.req("R-032")
def test_a_series_can_be_fetched(api):
    resource = room(api)
    series = ok(repeat(api, resource, repeat="weekly", count=3), 201)
    assert series_view(ok(api.get(f"/series/{series['id']}"))) == series_view(series)
    refused(api.get("/series/no-such-series"), 404, "not_found")
    refused(api.get(f"/series/{series['bookings'][0]['id']}"), 404, "not_found")


@pytest.mark.req("R-032")
def test_every_booking_says_which_series_it_is_in(api):
    resource = room(api)
    alone = ok(book(api, resource, at(7), at(8)), 201)
    assert alone["series_id"] is None
    series = ok(repeat(api, resource, count=2), 201)
    first = series["bookings"][0]
    assert ok(api.get(f"/bookings/{first['id']}"))["series_id"] == series["id"]
    assert ok(api.get(f"/bookings/{alone['id']}"))["series_id"] is None
    assert [booking["series_id"] for booking in listed(api, resource)] == [None, series["id"], series["id"]]
    assert ok(move(api, first, title="Renamed"))["series_id"] == series["id"]
    assert ok(api.post(f"/bookings/{first['id']}/cancel", user="ana"))["series_id"] == series["id"]


@pytest.mark.req("R-032", "R-034")
def test_a_series_keeps_its_order_and_its_bookings_however_they_change(api):
    resource = room(api)
    series = series_view(ok(repeat(api, resource, count=3), 201))
    first, second, third = series["bookings"]
    moved = full(ok(move(api, first, start=at(9, day=10), end=at(10, day=10))))
    cancelled = full(ok(api.post(f"/bookings/{second['id']}/cancel", user="ana")))
    assert series_view(ok(api.get(f"/series/{series['id']}"))) == {**series, "bookings": [moved, cancelled, third]}
    assert listed(api, resource) == [third, moved]


@pytest.mark.req("R-033")
def test_cancelling_a_series_cancels_its_bookings(api):
    resource = room(api)
    series = series_view(ok(repeat(api, resource, count=4), 201))
    other = full(ok(book(api, resource, at(12), at(13)), 201))
    answer = series_view(ok(api.post(f"/series/{series['id']}/cancel", user="ana")))
    assert answer == {**series, "bookings": [{**booking, "status": "cancelled"} for booking in series["bookings"]]}
    assert series_view(ok(api.get(f"/series/{series['id']}"))) == answer
    assert listed(api, resource) == [other]
    assert api.free(resource, at(8), at(12)) == spans((at(8), at(12)))
    assert book(api, resource, at(9), at(10), user="ben").status_code == 201


@pytest.mark.req("R-013", "R-015", "R-033")
def test_only_its_user_can_cancel_a_series(api):
    resource = room(api)
    series = series_view(ok(repeat(api, resource, user="ana"), 201))
    refused(api.post(f"/series/{series['id']}/cancel", user="ben"), 403, "forbidden")
    refused(api.post(f"/series/{series['id']}/cancel"), 401, "user_required")
    refused(api.post("/series/no-such-series/cancel", user="ana"), 404, "not_found")
    refused(api.post("/series/no-such-series/cancel"), 401, "user_required")
    assert listed(api, resource) == series["bookings"]


@pytest.mark.req("R-033")
def test_cancelling_a_series_succeeds_even_when_nothing_is_left_to_cancel(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=2), 201)
    once = series_view(ok(api.post(f"/series/{series['id']}/cancel", user="ana")))
    again = series_view(ok(api.post(f"/series/{series['id']}/cancel", user="ana")))
    assert again == once
    assert [booking["status"] for booking in again["bookings"]] == ["cancelled", "cancelled"]


@pytest.mark.req("R-034")
def test_cancelling_one_booking_leaves_the_rest_of_its_series(api):
    resource = room(api)
    series = series_view(ok(repeat(api, resource, count=3), 201))
    first, second, third = series["bookings"]
    ok(api.post(f"/bookings/{second['id']}/cancel", user="ana"))
    assert listed(api, resource) == [first, third]
    refused(api.post(f"/bookings/{second['id']}/cancel", user="ana"), 409, "already_cancelled")
    after = series_view(ok(api.post(f"/series/{series['id']}/cancel", user="ana")))
    assert [booking["status"] for booking in after["bookings"]] == ["cancelled"] * 3


@pytest.mark.req("R-034")
def test_a_booking_in_a_series_is_changed_alone_and_by_its_user_only(api):
    resource = room(api)
    series = series_view(ok(repeat(api, resource, count=3), 201))
    first, second, third = series["bookings"]
    refused(move(api, second, user="ben", title="Mine now"), 403, "forbidden")
    refused(api.post(f"/bookings/{second['id']}/cancel", user="ben"), 403, "forbidden")
    refused(move(api, second, start=at(9, day=2), end=at(10, day=2)), 409, "conflict")
    changed = full(ok(move(api, second, title="Longer", end=at(11, day=1))))
    assert changed == {**second, "title": "Longer", "end": at(11, day=1)}
    assert listed(api, resource) == [first, changed, third]


@pytest.mark.req("R-007", "R-034")
def test_bookings_in_a_series_hold_their_intervals_like_any_other(api):
    resource = room(api)
    ok(repeat(api, resource, start=at(9), end=at(10), count=3), 201)
    for day in range(3):
        refused(book(api, resource, at(9, 30, day=day), at(10, 30, day=day), user="ben"), 409, "conflict")
    refused(repeat(api, resource, user="ben", start=at(9, 45, day=2), end=at(10, 15, day=2), repeat="weekly", count=2), 409, "conflict")
    assert book(api, resource, at(9, day=3), at(10, day=3), user="ben").status_code == 201
    ok(change(api, resource, opens="09:00", closes="10:00"))
    assert len(listed(api, resource)) == 4
