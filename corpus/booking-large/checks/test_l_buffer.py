"""Requirement change 1 on this rung: the buffer, where it meets what this rung adds."""

import pytest

from helpers import at, ok, refused, spans
from large import (alter, call_off, close, date, days, entry, entry_view, extend, family, held, label, log, queue, relocate, reserve,
                   reserve_in)
from medium import change, next_free, repeat, room, see
from test_l_persistence import (bookings_and_versions_are_as_they_were, closures_are_as_they_were, rules_still_hold,
                                series_are_as_they_were, settings_and_histories_are_as_they_were, store, the_waiting_list_still_moves,
                                waiting_entries_are_as_they_were)

pytestmark = pytest.mark.since("buffer")
after_upgrade = pytest.mark.phase("after_upgrade")


@pytest.mark.req("R-007", "R-061")
def test_a_group_booking_keeps_the_buffer(api):
    group = label("pool")
    first, second = family(api, 2, group=group)
    ok(change(api, first, buffer_minutes=30))
    ok(reserve(api, first, at(9), at(10), user="ben"), 201)
    assert ok(reserve_in(api, group, at(10, 15), at(11)), 201)["resource_id"] == second["id"]
    assert ok(reserve_in(api, group, at(10, 30), at(11), user="cho"), 201)["resource_id"] == first["id"]
    ok(change(api, second, group=None))
    refused(reserve_in(api, group, at(8), at(8, 45), user="dan"), 409, "none_free")


@pytest.mark.req("R-007", "R-070")
def test_a_booking_within_the_buffer_is_in_the_way(api):
    resource = room(api, buffer_minutes=30)
    ok(reserve(api, resource, at(9), at(10)), 201)
    assert ok(queue(api, resource, at(10, 15), at(11)), 201)["status"] == "waiting"
    assert ok(queue(api, resource, at(8), at(8, 45)), 201)["status"] == "waiting"
    refused(queue(api, resource, at(10, 30), at(11)), 409, "not_needed")


@pytest.mark.req("R-007", "R-071")
def test_the_waiting_list_keeps_the_buffer(api):
    resource = room(api, buffer_minutes=30)
    early = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    late = ok(reserve(api, resource, at(11, 30), at(12, 30), user="ben"), 201)
    wanted = ok(queue(api, resource, at(10, 15), at(11, 15), user="zoe"), 201)
    ok(call_off(api, early))
    assert entry(api, wanted) == entry_view(wanted)
    ok(call_off(api, late, user="ben"))
    assert entry(api, wanted)["status"] == "fulfilled"
    assert [(found["user_id"], found["start"]) for found in held(api, resource)] == [("zoe", at(10, 15))]


@pytest.mark.req("R-007", "R-076")
def test_a_move_keeps_the_buffer_of_the_new_resource(api):
    here, there = room(api, buffer_minutes=60), room(api, buffer_minutes=30)
    ok(reserve(api, there, at(10, 15), at(11), user="ben"), 201)
    booking = ok(reserve(api, here, at(9), at(10)), 201)
    refused(relocate(api, booking, there), 409, "conflict")
    ok(alter(api, booking, start=at(8, 45), end=at(9, 45)))
    assert ok(relocate(api, booking, there))["resource_id"] == there["id"]
    other = ok(reserve(api, there, at(12), at(13), user="cho"), 201)
    ok(reserve(api, here, at(13, 30), at(14), user="dan"), 201)
    refused(relocate(api, other, here, user="cho"), 409, "conflict")


@pytest.mark.req("R-007", "R-085")
def test_an_extension_keeps_the_buffer(api):
    resource = room(api, buffer_minutes=30)
    series = ok(repeat(api, resource, count=2), 201)
    blocker = ok(reserve(api, resource, at(10, 15, day=2), at(11, day=2), user="ben"), 201)
    refused(extend(api, series, 1), 409, "conflict")
    assert ok(api.get(f"/series/{series['id']}"))["count"] == 2
    ok(alter(api, blocker, user="ben", start=at(10, 30, day=2)))
    assert ok(extend(api, series, 1))["count"] == 3


@pytest.mark.req("R-064", "R-065")
def test_a_closure_needs_no_buffer(api):
    resource = room(api, buffer_minutes=60)
    ok(reserve(api, resource, at(9), at(10)), 201)
    assert ok(close(api, resource, at(10), at(11)), 201)["start"] == at(10)
    assert ok(reserve(api, resource, at(11), at(12), user="ben"), 201)["start"] == at(11)
    refused(close(api, resource, at(11, 45), at(13)), 409, "conflict")
    assert ok(close(api, resource, at(12), at(13)), 201)["start"] == at(12)
    refused(reserve(api, resource, at(12, 30), at(13, 30), user="cho"), 422, "closed")
    assert ok(reserve(api, resource, at(13), at(14), user="cho"), 201)["start"] == at(13)


@pytest.mark.req("R-014", "R-068")
def test_availability_widens_bookings_but_not_closures(api):
    resource = room(api, buffer_minutes=30)
    ok(reserve(api, resource, at(9), at(10)), 201)
    ok(close(api, resource, at(12), at(13)), 201)
    assert api.free(resource, at(8), at(14)) == spans((at(8), at(8, 30)), (at(10, 30), at(12)), (at(13), at(14)))
    ok(close(api, resource, at(10), at(10, 15)), 201)
    assert api.free(resource, at(8), at(14)) == spans((at(8), at(8, 30)), (at(10, 30), at(12)), (at(13), at(14)))


@pytest.mark.req("R-039", "R-068")
def test_the_next_free_slot_keeps_the_buffer_and_passes_over_closures(api):
    resource = room(api, buffer_minutes=30)
    ok(close(api, resource, at(9), at(10)), 201)
    ok(reserve(api, resource, at(10), at(11)), 201)
    assert next_free(api, resource, at(8, 15), 60) == {"start": at(11, 30), "end": at(12, 30)}
    assert next_free(api, resource, at(8), 60) == {"start": at(8), "end": at(9)}


@pytest.mark.req("R-090")
def test_the_free_minutes_of_a_day_follow_the_buffer(api):
    resource = room(api, buffer_minutes=30, opens="08:00", closes="18:00")
    ok(reserve(api, resource, at(9), at(10)), 201)
    ok(close(api, resource, at(17), at(18)), 201)
    assert days(api, resource, date(0), date(0)) == [
        {"date": date(0), "open_minutes": 600, "booked_minutes": 60, "bookings": 1, "free_minutes": 420}]


@pytest.mark.req("R-089")
def test_a_new_buffer_is_in_the_history_of_the_resource(api):
    resource = room(api)
    ok(change(api, resource, user="ana", buffer_minutes=30, capacity=3))
    last = log(api, resource)[-1]
    assert (last["action"], last["by"], last["changes"]) == (
        "changed", "ana", {"buffer_minutes": {"from": 0, "to": 30}, "capacity": {"from": 0, "to": 3}})
    ok(change(api, resource, buffer_minutes=30))
    assert len(log(api, resource)) == 2


@pytest.mark.req("R-016")
def test_a_bad_buffer_has_its_place_among_the_reasons_for_refusal(api):
    taken = room(api)["name"]
    refused(api.post("/resources", json={"name": taken, "daily_limit": 99, "buffer_minutes": 20, "capacity": -1}), 422, "invalid_limit")
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 20, "capacity": -1}), 422, "invalid_buffer")
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 15, "capacity": -1}), 422, "invalid_setting")
    resource = room(api)
    refused(change(api, resource, buffer_minutes=20, group="Floor"), 422, "invalid_buffer")
    refused(change(api, resource, buffer_minutes=30, group="Floor"), 422, "invalid_setting")
    assert see(api, resource)["buffer_minutes"] == 0


@pytest.mark.req("R-020")
@pytest.mark.phase("before_upgrade")
def test_store_data_of_this_rung_before_the_buffer_arrives(api, state):
    state["large buffer upgrade"] = store(api)


@pytest.mark.req("R-020")
@after_upgrade
def test_settings_and_resource_histories_are_unchanged_by_the_buffer_upgrade(api, state):
    stored = state["large buffer upgrade"]
    settings_and_histories_are_as_they_were(api, stored)
    assert see(api, stored["fitted"])["buffer_minutes"] == 0 and see(api, stored["plain"])["buffer_minutes"] == 0


@pytest.mark.req("R-020")
@after_upgrade
def test_closures_and_waiting_entries_are_unchanged_by_the_buffer_upgrade(api, state):
    closures_are_as_they_were(api, state["large buffer upgrade"])
    waiting_entries_are_as_they_were(api, state["large buffer upgrade"])


@pytest.mark.req("R-020")
@after_upgrade
def test_bookings_versions_and_series_are_unchanged_by_the_buffer_upgrade(api, state):
    bookings_and_versions_are_as_they_were(api, state["large buffer upgrade"])
    series_are_as_they_were(api, state["large buffer upgrade"])


@pytest.mark.req("R-020")
@after_upgrade
def test_the_rules_and_the_waiting_list_still_work_after_the_buffer_upgrade(api, state):
    rules_still_hold(api, state["large buffer upgrade"])
    the_waiting_list_still_moves(api, state["large buffer upgrade"])
