"""Requirement change 1 on this rung: the buffer beside opening hours, limits, Series and the new ways to read."""

import pytest

from helpers import at, ok, refused, spans, unique
from medium import book, change, free_ids, listed, next_free, repeat, room, see, settings, usage
from test_m_persistence import (rules_still_hold, series_and_histories_are_as_they_were, settings_are_as_they_were, store,
                                used_keys_still_count)

pytestmark = pytest.mark.since("buffer")
after_upgrade = pytest.mark.phase("after_upgrade")


@pytest.mark.req("R-018", "R-019")
def test_the_buffer_sits_beside_the_other_settings(api):
    resource = room(api, opens="08:00", closes="18:00", daily_limit=2, buffer_minutes=15)
    assert resource["buffer_minutes"] == 15
    after = ok(change(api, resource, buffer_minutes=30, daily_limit=3))
    assert (after["buffer_minutes"], after["daily_limit"]) == (30, 3)
    assert settings(after) == {**settings(resource), "daily_limit": 3}
    assert ok(change(api, resource, closes="20:00"))["buffer_minutes"] == 30
    assert ok(change(api, resource, buffer_minutes=0))["closes"] == "20:00"
    assert see(api, resource)["buffer_minutes"] == 0


@pytest.mark.req("R-016", "R-018")
def test_buffer_refusals_keep_their_place_in_the_listed_order(api):
    taken = room(api)["name"]
    refused(api.post("/resources", json={"name": " ", "buffer_minutes": 20}), 422, "invalid_name")
    refused(api.post("/resources", json={"name": taken, "opens": "9", "closes": "18:00", "buffer_minutes": 20}), 422, "invalid_hours")
    refused(api.post("/resources", json={"name": taken, "daily_limit": 99, "buffer_minutes": 20}), 422, "invalid_limit")
    refused(api.post("/resources", json={"name": taken, "daily_limit": 9, "buffer_minutes": 20}), 422, "invalid_buffer")
    resource = room(api, buffer_minutes=15)
    refused(change(api, resource, daily_limit=99, buffer_minutes=20), 422, "invalid_limit")
    refused(change(api, resource, daily_limit=9, buffer_minutes=20), 422, "invalid_buffer")
    refused(change(api, resource, daily_limit=9, buffer_minutes="20"), 400, "invalid_request")
    assert (see(api, resource)["daily_limit"], see(api, resource)["buffer_minutes"]) == (0, 15)


@pytest.mark.req("R-007", "R-030")
def test_a_series_keeps_the_buffer_from_other_bookings(api):
    resource = room(api, buffer_minutes=30)
    taken = ok(book(api, resource, at(10, 15, day=2), at(11, day=2), user="ben"), 201)
    refused(repeat(api, resource, start=at(9), end=at(10), count=4), 409, "conflict")
    refused(repeat(api, resource, start=at(11, 15), end=at(12), count=4), 409, "conflict")
    assert [booking["id"] for booking in listed(api, resource)] == [taken["id"]]
    assert ok(repeat(api, resource, start=at(9), end=at(9, 45), count=4), 201)["count"] == 4
    assert ok(repeat(api, resource, user="cho", start=at(11, 30), end=at(12), count=4), 201)["count"] == 4


@pytest.mark.req("R-007", "R-029")
def test_the_bookings_of_one_series_keep_the_buffer_from_each_other(api):
    resource = room(api, buffer_minutes=60)
    assert ok(repeat(api, resource, start=at(9), end=at(17), repeat="daily", count=3), 201)["count"] == 3
    refused(book(api, resource, at(17, 45), at(18, 45), user="ben"), 409, "conflict")
    assert book(api, resource, at(18), at(19), user="ben").status_code == 201


@pytest.mark.req("R-014", "R-038")
def test_availability_widens_bookings_but_not_closed_time(api):
    resource = room(api, opens="08:00", closes="18:00", buffer_minutes=30)
    assert api.free(resource, at(0), at(0, day=1)) == spans((at(8), at(18)))
    ok(book(api, resource, at(9), at(10)), 201)
    assert api.free(resource, at(0), at(0, day=1)) == spans((at(8), at(8, 30)), (at(10, 30), at(18)))
    ok(book(api, resource, at(8), at(8, 30), user="ben"), 201)
    ok(book(api, resource, at(17), at(18), user="ben"), 201)
    assert api.free(resource, at(0), at(0, day=2)) == spans((at(10, 30), at(16, 30)), (at(8, day=1), at(18, day=1)))


@pytest.mark.req("R-007", "R-039")
def test_the_next_free_slot_keeps_the_buffer(api):
    resource = room(api, buffer_minutes=30)
    ok(book(api, resource, at(9), at(10)), 201)
    assert next_free(api, resource, at(9), 30) == {"start": at(10, 30), "end": at(11)}
    assert next_free(api, resource, at(7), 60) == {"start": at(7), "end": at(8)}
    assert next_free(api, resource, at(7, 45), 60) == {"start": at(10, 30), "end": at(11, 30)}
    assert next_free(api, resource, at(8), 30) == {"start": at(8), "end": at(8, 30)}
    ok(change(api, resource, buffer_minutes=0))
    assert next_free(api, resource, at(9), 30) == {"start": at(10), "end": at(10, 30)}


@pytest.mark.req("R-007", "R-041")
def test_free_resources_keep_the_buffer(api):
    resource = room(api, buffer_minutes=30)
    ok(book(api, resource, at(9), at(10)), 201)
    assert resource["id"] not in free_ids(api, at(10), at(11))
    assert resource["id"] not in free_ids(api, at(8), at(8, 45))
    assert resource["id"] in free_ids(api, at(10, 30), at(11))
    assert resource["id"] in free_ids(api, at(8), at(8, 30))


@pytest.mark.req("R-019", "R-042")
def test_the_buffer_changes_neither_usage_nor_the_daily_limit(api):
    resource, user = room(api, buffer_minutes=60, daily_limit=2), unique("user").replace(" ", "-")
    ok(book(api, resource, at(9), at(10), user=user), 201)
    ok(book(api, resource, at(11), at(12), user=user), 201)
    refused(book(api, resource, at(13), at(14), user=user), 409, "limit_reached")
    refused(book(api, resource, at(12, 30), at(13, 30), user=user), 409, "conflict")
    assert usage(api, resource, at(8), at(13)) == {"booked_minutes": 120, "bookings": 2,
                                                  "by_user": {user: {"booked_minutes": 120, "bookings": 2}}}


@pytest.mark.req("R-020")
@pytest.mark.phase("before_upgrade")
def test_store_medium_data_before_the_upgrade(api, state):
    state["medium upgrade"] = store(api)


@pytest.mark.req("R-020")
@after_upgrade
def test_old_settings_are_unchanged_and_have_no_buffer(api, state):
    stored = state["medium upgrade"]
    settings_are_as_they_were(api, stored)
    for name in ("timed", "gone", "plain"):
        assert see(api, stored[name])["buffer_minutes"] == 0


@pytest.mark.req("R-020")
@after_upgrade
def test_old_rules_still_hold_after_the_upgrade(api, state):
    rules_still_hold(api, state["medium upgrade"])


@pytest.mark.req("R-020")
@after_upgrade
def test_old_series_and_histories_are_unchanged(api, state):
    series_and_histories_are_as_they_were(api, state["medium upgrade"])


@pytest.mark.req("R-020")
@after_upgrade
def test_keys_used_before_the_upgrade_still_count(api, state):
    used_keys_still_count(api, state["medium upgrade"])
