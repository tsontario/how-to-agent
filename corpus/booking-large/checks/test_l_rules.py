"""R-047 to R-053: Booking rules."""

import pytest

from helpers import at, ok, refused, unique
from large import alter, call_off, fetch, from_now, held, on, reserve, rules, whole
from medium import actions, change, room, see, settings, someone, together

USUAL = {"min_minutes": 15, "max_minutes": 480, "min_notice_minutes": 0, "max_days_ahead": 0, "weekly_limit": 0}
A_WEEK = 7 * 24 * 60


@pytest.mark.req("R-047")
def test_a_resource_has_the_usual_booking_rules_unless_others_are_given(api):
    assert rules(room(api)) == USUAL
    strict = {"min_minutes": 30, "max_minutes": 120, "min_notice_minutes": 60, "max_days_ahead": 90, "weekly_limit": 3}
    resource = room(api, **strict)
    assert rules(resource) == strict
    assert rules(see(api, resource)) == strict
    assert rules(next(entry for entry in ok(api.get("/resources")) if entry["id"] == resource["id"])) == strict
    widest = {"min_minutes": 480, "max_minutes": 480, "min_notice_minutes": 10080, "max_days_ahead": 365, "weekly_limit": 100}
    assert rules(room(api, **widest)) == widest
    assert rules(room(api, max_minutes=15)) == {**USUAL, "max_minutes": 15}


@pytest.mark.req("R-047")
def test_booking_rules_can_be_changed_one_at_a_time(api):
    resource = room(api, min_minutes=30, max_minutes=120, daily_limit=2)
    after = ok(change(api, resource, max_minutes=240))
    assert rules(after) == {**rules(resource), "max_minutes": 240}
    after = ok(change(api, resource, min_notice_minutes=30, weekly_limit=2, max_days_ahead=60))
    assert rules(after) == {"min_minutes": 30, "max_minutes": 240, "min_notice_minutes": 30, "max_days_ahead": 60, "weekly_limit": 2}
    assert rules(see(api, resource)) == rules(after)
    assert settings(after) == settings(resource)
    assert rules(ok(change(api, resource, weekly_limit=0, max_days_ahead=0)))["weekly_limit"] == 0


BAD_RULES = {
    "shortest not a multiple of 15": {"min_minutes": 20}, "shortest of 0": {"min_minutes": 0},
    "shortest above 480": {"min_minutes": 495, "max_minutes": 480}, "longest not a multiple of 15": {"max_minutes": 100},
    "longest of 0": {"max_minutes": 0}, "longest above 480": {"max_minutes": 495}, "negative notice": {"min_notice_minutes": -15},
    "notice above a week": {"min_notice_minutes": 10081}, "notice with a fraction": {"min_notice_minutes": 30.5},
    "negative days ahead": {"max_days_ahead": -1}, "days ahead above 365": {"max_days_ahead": 366},
    "days ahead with a fraction": {"max_days_ahead": 1.5}, "negative weekly limit": {"weekly_limit": -1},
    "weekly limit above 100": {"weekly_limit": 101}, "weekly limit with a fraction": {"weekly_limit": 2.5},
    "shortest above longest": {"min_minutes": 120, "max_minutes": 60},
}


@pytest.mark.req("R-047")
@pytest.mark.parametrize("fields", BAD_RULES.values(), ids=BAD_RULES.keys())
def test_a_bad_booking_rule_is_refused(api, fields):
    name = unique("Ruled")
    refused(api.post("/resources", json={"name": name, **fields}), 422, "invalid_setting")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]
    resource = room(api)
    refused(change(api, resource, **fields), 422, "invalid_setting")
    assert rules(see(api, resource)) == USUAL


@pytest.mark.req("R-047")
def test_the_shortest_booking_cannot_be_longer_than_the_longest(api):
    resource = room(api, min_minutes=30, max_minutes=60)
    refused(change(api, resource, min_minutes=75), 422, "invalid_setting")
    refused(change(api, resource, max_minutes=15), 422, "invalid_setting")
    assert rules(see(api, resource)) == rules(resource)
    assert ok(change(api, resource, min_minutes=60))["min_minutes"] == 60
    assert rules(ok(change(api, resource, min_minutes=90, max_minutes=120)))["min_minutes"] == 90
    refused(api.post("/resources", json={"name": unique("Ruled"), "max_minutes": 15, "min_minutes": 30}), 422, "invalid_setting")


@pytest.mark.req("R-016", "R-047")
@pytest.mark.parametrize("name", USUAL)
def test_a_booking_rule_must_be_a_number(api, name):
    refused(api.post("/resources", json={"name": unique("Ruled"), name: "30"}), 400, "invalid_request")
    resource = room(api)
    refused(change(api, resource, **{name: "30"}), 400, "invalid_request")
    refused(change(api, resource, **{name: None}), 400, "invalid_request")
    assert rules(see(api, resource)) == USUAL


@pytest.mark.req("R-048")
def test_a_booking_must_be_of_a_length_the_resource_allows(api):
    resource = room(api, min_minutes=30, max_minutes=120)
    refused(reserve(api, resource, at(9), at(9, 15)), 422, "too_short")
    refused(reserve(api, resource, at(9), at(11, 15)), 422, "too_long")
    assert held(api, resource) == []
    assert ok(reserve(api, resource, at(9), at(9, 30)), 201)["end"] == at(9, 30)
    assert ok(reserve(api, resource, at(10), at(12)), 201)["end"] == at(12)
    assert ok(reserve(api, room(api), at(9), at(9, 15)), 201)["end"] == at(9, 15)


@pytest.mark.req("R-048")
def test_a_change_must_leave_a_booking_of_a_length_the_resource_allows(api):
    resource = room(api, min_minutes=30, max_minutes=120)
    booking = whole(ok(reserve(api, resource, at(9), at(10)), 201))
    refused(alter(api, booking, end=at(9, 15)), 422, "too_short")
    refused(alter(api, booking, start=at(9, 45)), 422, "too_short")
    refused(alter(api, booking, end=at(11, 15)), 422, "too_long")
    refused(alter(api, booking, start=at(13), end=at(15, 30)), 422, "too_long")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, end=at(11)))["end"] == at(11)
    assert ok(alter(api, booking, start=at(10, 30)))["start"] == at(10, 30)


@pytest.mark.req("R-049")
def test_a_booking_needs_the_notice_the_resource_asks_for(api):
    resource, soon = room(api, min_notice_minutes=120), from_now()
    refused(reserve(api, resource, soon(60), soon(120)), 422, "too_soon")
    refused(reserve(api, resource, soon(105), soon(165)), 422, "too_soon")
    assert held(api, resource, soon(0), soon(600)) == []
    assert ok(reserve(api, resource, soon(150), soon(210)), 201)["start"] == soon(150)
    assert ok(reserve(api, room(api), soon(15), soon(75)), 201)["start"] == soon(15)


@pytest.mark.req("R-049")
def test_a_change_cannot_bring_a_booking_inside_the_notice(api):
    resource, soon = room(api, min_notice_minutes=120), from_now()
    booking = whole(ok(reserve(api, resource, soon(300), soon(360)), 201))
    refused(alter(api, booking, start=soon(60), end=soon(120)), 422, "too_soon")
    refused(alter(api, booking, start=soon(105)), 422, "too_soon")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, start=soon(150), end=soon(210)))["start"] == soon(150)


@pytest.mark.req("R-050")
def test_a_booking_cannot_start_further_ahead_than_the_resource_allows(api):
    resource, soon = room(api, max_days_ahead=7), from_now()
    refused(reserve(api, resource, soon(A_WEEK + 30), soon(A_WEEK + 90)), 422, "too_far_ahead")
    refused(reserve(api, resource, at(9), at(10)), 422, "too_far_ahead")
    assert held(api, resource, soon(0), at(0, day=40)) == []
    assert ok(reserve(api, resource, soon(A_WEEK - 30), soon(A_WEEK + 30)), 201)["start"] == soon(A_WEEK - 30)
    assert ok(reserve(api, resource, soon(1440), soon(1500)), 201)["start"] == soon(1440)
    assert ok(reserve(api, room(api, max_days_ahead=365), at(9), at(10)), 201)["start"] == at(9)


@pytest.mark.req("R-050")
def test_a_change_cannot_take_a_booking_too_far_ahead(api):
    resource, soon = room(api, max_days_ahead=7), from_now()
    booking = whole(ok(reserve(api, resource, soon(1440), soon(1500)), 201))
    refused(alter(api, booking, start=at(9), end=at(10)), 422, "too_far_ahead")
    refused(alter(api, booking, start=soon(A_WEEK + 30), end=soon(A_WEEK + 90)), 422, "too_far_ahead")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, start=soon(2880), end=soon(2940)))["start"] == soon(2880)


@pytest.mark.req("R-051")
def test_a_user_cannot_pass_the_weekly_limit(api):
    resource = room(api, weekly_limit=2)
    ok(reserve(api, resource, on(0, 9), on(0, 10)), 201)
    late = ok(reserve(api, resource, on(6, 22), on(6, 23)), 201)
    refused(reserve(api, resource, on(3, 9), on(3, 10)), 409, "limit_reached")
    refused(reserve(api, resource, on(0, 0), on(0, 1)), 409, "limit_reached")
    refused(reserve(api, resource, on(6, 23, 30), on(0, 0, 30, week=1)), 409, "limit_reached")
    assert len(held(api, resource)) == 2
    assert ok(reserve(api, resource, on(0, 0, week=1), on(0, 1, week=1)), 201)["start"] == on(0, 0, week=1)
    assert ok(reserve(api, resource, on(3, 9), on(3, 10), user="ben"), 201)["user_id"] == "ben"
    ok(call_off(api, late))
    assert ok(reserve(api, resource, on(3, 12), on(3, 13)), 201)["start"] == on(3, 12)
    refused(reserve(api, resource, on(4, 12), on(4, 13)), 409, "limit_reached")


@pytest.mark.req("R-051")
def test_a_week_runs_from_monday_to_sunday(api):
    resource = room(api, weekly_limit=1)
    ok(reserve(api, resource, on(6, 9), on(6, 10)), 201)
    refused(reserve(api, resource, on(0, 9), on(0, 10)), 409, "limit_reached")
    assert ok(reserve(api, resource, on(0, 9, week=1), on(0, 10, week=1)), 201)["start"] == on(0, 9, week=1)
    assert ok(reserve(api, resource, on(6, 9, week=-1), on(6, 10, week=-1)), 201)["start"] == on(6, 9, week=-1)
    refused(reserve(api, resource, on(6, 9, week=1), on(6, 10, week=1)), 409, "limit_reached")


@pytest.mark.req("R-051")
def test_the_weekly_limit_counts_when_a_booking_moves_into_another_week(api):
    resource = room(api, weekly_limit=1)
    first = ok(reserve(api, resource, on(1, 9), on(1, 10)), 201)
    second = whole(ok(reserve(api, resource, on(1, 9, week=1), on(1, 10, week=1)), 201))
    refused(alter(api, second, start=on(3, 9), end=on(3, 10)), 409, "limit_reached")
    assert fetch(api, second) == second
    assert ok(alter(api, first, start=on(4, 9), end=on(4, 10)))["start"] == on(4, 9)
    assert ok(alter(api, second, start=on(5, 9, week=1), end=on(5, 10, week=1)))["start"] == on(5, 9, week=1)
    assert ok(alter(api, second, start=on(2, 9, week=2), end=on(2, 10, week=2)))["start"] == on(2, 9, week=2)
    assert ok(alter(api, second, title="Moved on"))["title"] == "Moved on"


@pytest.mark.req("R-051")
def test_a_weekly_limit_of_0_is_no_limit_and_each_resource_counts_alone(api):
    resource, other = room(api), room(api, weekly_limit=1)
    for day in range(5):
        assert reserve(api, resource, on(day, 9), on(day, 10)).status_code == 201
    assert reserve(api, other, on(0, 11), on(0, 12)).status_code == 201
    refused(reserve(api, other, on(1, 11), on(1, 12)), 409, "limit_reached")


@pytest.mark.req("R-025", "R-051")
def test_the_daily_and_the_weekly_limit_both_hold(api):
    resource = room(api, daily_limit=1, weekly_limit=2)
    ok(reserve(api, resource, on(0, 9), on(0, 10)), 201)
    refused(reserve(api, resource, on(0, 12), on(0, 13)), 409, "limit_reached")
    ok(reserve(api, resource, on(1, 9), on(1, 10)), 201)
    refused(reserve(api, resource, on(2, 9), on(2, 10)), 409, "limit_reached")
    assert len(held(api, resource)) == 2


@pytest.mark.req("R-052")
def test_the_weekly_limit_holds_when_requests_arrive_together(api):
    for week in range(3):
        resource, user = room(api, weekly_limit=1), someone()
        calls = [lambda day=day: reserve(api, resource, on(day, 9, week=week), on(day, 10, week=week), user=user) for day in range(7)]
        responses = together(calls)
        assert sorted(response.status_code for response in responses) == [201] + [409] * 6
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "limit_reached")
        assert len(held(api, resource)) == 1


@pytest.mark.req("R-053")
def test_changing_the_booking_rules_leaves_bookings_as_they_are(api):
    resource = room(api)
    short = whole(ok(reserve(api, resource, on(0, 9), on(0, 9, 15)), 201))
    long = whole(ok(reserve(api, resource, on(0, 10), on(0, 17)), 201))
    third = whole(ok(reserve(api, resource, on(1, 10), on(1, 11)), 201))
    ok(change(api, resource, min_minutes=30, max_minutes=120, weekly_limit=1, max_days_ahead=1, min_notice_minutes=10080))
    assert held(api, resource) == [short, long, third]
    assert ok(alter(api, short, title="Kept"))["title"] == "Kept"
    assert actions(api, long) == ["created"]
    refused(reserve(api, resource, on(2, 9), on(2, 10)), 422, "too_far_ahead")
