"""Requirement change 2 on this rung: managers, where they meet what this rung adds."""

import pytest

from helpers import at, ok, refused
from large import (call_off, cancel_many, close, closure_view, closures, entry, extend, fetch, hand, log, queue, relocate, reopen, reserve,
                   retitle, whole)
from medium import change, history, repeat, retire, room, see, someone
from test_l_persistence import (bookings_and_versions_are_as_they_were, closures_are_as_they_were, rules_still_hold,
                                series_are_as_they_were, settings_and_histories_are_as_they_were, store, the_waiting_list_still_moves,
                                waiting_entries_are_as_they_were)

pytestmark = pytest.mark.since("managers")
after_upgrade = pytest.mark.phase("after_upgrade")


@pytest.mark.req("R-015", "R-045")
def test_only_a_manager_can_add_a_closure_to_a_resource_that_has_managers(api):
    resource = room(api, managers=["mia", "max"])
    refused(close(api, resource), 401, "user_required")
    refused(close(api, resource, user=""), 401, "user_required")
    refused(close(api, resource, user="ana"), 403, "forbidden")
    refused(close(api, resource, user="MIA"), 403, "forbidden")
    assert closures(api, resource) == []
    closure = closure_view(ok(close(api, resource, user="max"), 201))
    assert closures(api, resource) == [closure]
    refused(reserve(api, resource, at(9), at(10), user="mia"), 422, "closed")


@pytest.mark.req("R-015", "R-045")
def test_only_a_manager_can_remove_a_closure_of_a_resource_that_has_managers(api):
    resource = room(api, managers=["mia", "max"])
    closure = closure_view(ok(close(api, resource, user="max"), 201))
    refused(reopen(api, closure), 401, "user_required")
    refused(reopen(api, closure, user="ana"), 403, "forbidden")
    assert closures(api, resource) == [closure]
    assert closure_view(ok(api.get(f"/closures/{closure['id']}"))) == closure
    assert closure_view(ok(reopen(api, closure, user="mia"))) == closure
    assert closures(api, resource) == []


@pytest.mark.req("R-045")
def test_the_closures_of_a_resource_with_no_managers_are_open_to_anyone(api):
    resource = room(api)
    first = ok(close(api, resource, at(9), at(10)), 201)
    second = ok(close(api, resource, at(11), at(12), user="ana"), 201)
    ok(reopen(api, first, user="ben"))
    ok(change(api, resource, managers=["mia"]))
    refused(reopen(api, second, user="ana"), 403, "forbidden")
    refused(close(api, resource, at(13), at(14), user="ana"), 403, "forbidden")
    ok(change(api, resource, user="mia", managers=[]))
    ok(reopen(api, second))
    assert ok(close(api, resource, at(13), at(14)), 201)["start"] == at(13)


@pytest.mark.req("R-016", "R-045")
def test_closure_refusals_keep_the_listed_order_when_there_are_managers(api):
    resource = room(api, managers=["mia"])
    path = f"/resources/{resource['id']}/closures"
    refused(api.post("/resources/no-such-resource/closures", json={}), 404, "not_found")
    refused(api.post(path, json={"title": "Repairs"}), 401, "user_required")
    refused(api.post(path, user="ana", json={"title": "Repairs"}), 400, "invalid_request")
    refused(close(api, resource, user="ana", title=""), 403, "forbidden")
    refused(close(api, resource, user="mia", title=""), 422, "invalid_title")
    refused(reopen(api, {"id": "no-such-closure"}), 404, "not_found")
    closure = ok(close(api, resource, user="mia"), 201)
    ok(retire(api, resource, user="mia"))
    refused(close(api, resource, at(11), at(12), user="ana"), 403, "forbidden")
    refused(close(api, resource, at(11), at(12), user="mia"), 409, "resource_retired")
    refused(reopen(api, closure, user="ana"), 403, "forbidden")
    assert closure_view(ok(reopen(api, closure, user="mia"))) == closure_view(closure)


@pytest.mark.req("R-013", "R-071", "R-072")
def test_a_booking_cancelled_by_a_manager_goes_to_the_first_in_line(api):
    resource = room(api, managers=["mia"])
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    series = ok(repeat(api, resource, user="ana", start=at(13), end=at(14), count=2), 201)
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    later = ok(queue(api, resource, at(13), at(14, 30), user="yan"), 201)
    ok(call_off(api, booking, user="mia"))
    made = {"id": entry(api, wanted)["booking_id"]}
    assert [(found["action"], found["by"]) for found in history(api, made)] == [("created", "zoe")]
    assert fetch(api, made)["user_id"] == "zoe"
    ok(api.post(f"/series/{series['id']}/cancel", user="mia"))
    assert entry(api, later)["status"] == "fulfilled"
    assert history(api, {"id": entry(api, later)["booking_id"]})[0]["by"] == "yan"


@pytest.mark.req("R-076", "R-078", "R-084", "R-085")
def test_moving_handing_over_and_changing_a_series_stay_with_the_user(api):
    resource, other = room(api, managers=["mia"]), room(api, managers=["mia"])
    booking = whole(ok(reserve(api, resource, at(9), at(10), user="ana"), 201))
    series = ok(repeat(api, resource, user="ana", start=at(13), end=at(14), count=2), 201)
    refused(relocate(api, booking, other, user="mia"), 403, "forbidden")
    refused(hand(api, booking, "mia", user="mia"), 403, "forbidden")
    refused(retitle(api, series, "Managed", user="mia"), 403, "forbidden")
    refused(extend(api, series, 1, user="mia"), 403, "forbidden")
    assert fetch(api, booking) == booking
    after = ok(api.get(f"/series/{series['id']}"))
    assert (after["count"], after["title"]) == (2, "Stand-up")
    assert ok(relocate(api, booking, other))["resource_id"] == other["id"]
    assert ok(hand(api, booking, "mia"))["user_id"] == "mia"


@pytest.mark.req("R-093")
def test_a_manager_cannot_cancel_many_for_another_user(api):
    resource, user = room(api, managers=["mia"]), someone()
    booking = ok(reserve(api, resource, at(9), at(10), user=user), 201)
    refused(cancel_many(api, user, by="mia"), 403, "forbidden")
    assert fetch(api, booking)["status"] == "active"
    assert ok(call_off(api, booking, user="mia"))["status"] == "cancelled"


@pytest.mark.req("R-089")
def test_the_history_of_a_resource_names_the_manager_who_changed_it(api):
    resource = room(api, managers=["mia"])
    ok(change(api, resource, user="mia", managers=["mia", "max"], capacity=4))
    refused(change(api, resource, user="ana", capacity=5), 403, "forbidden")
    ok(retire(api, resource, user="max"))
    assert [(found["action"], found["by"], found["changes"]) for found in log(api, resource)] == [
        ("created", None, {}),
        ("changed", "mia", {"managers": {"from": ["mia"], "to": ["mia", "max"]}, "capacity": {"from": 0, "to": 4}}),
        ("retired", "max", {})]


@pytest.mark.req("R-016")
def test_bad_managers_have_their_place_among_the_reasons_for_refusal(api):
    taken = room(api)["name"]
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 20, "managers": ["a", "a"], "capacity": -1}), 422, "invalid_buffer")
    refused(api.post("/resources", json={"name": taken, "managers": ["a", "a"], "capacity": -1}), 422, "invalid_managers")
    refused(api.post("/resources", json={"name": taken, "managers": ["a"], "capacity": -1}), 422, "invalid_setting")
    resource = room(api, managers=["mia"])
    refused(change(api, resource, user="mia", managers=[""], weekly_limit=-1), 422, "invalid_managers")
    refused(change(api, resource, user="ana", managers=[""], weekly_limit=-1), 403, "forbidden")
    assert see(api, resource)["managers"] == ["mia"]


@pytest.mark.req("R-046")
@pytest.mark.phase("before_upgrade")
def test_store_data_of_this_rung_before_managers_arrive(api, state):
    state["large managers upgrade"] = store(api)


@pytest.mark.req("R-046")
@after_upgrade
def test_settings_and_resource_histories_are_unchanged_by_the_managers_upgrade(api, state):
    stored = state["large managers upgrade"]
    settings_and_histories_are_as_they_were(api, stored)
    assert see(api, stored["fitted"])["managers"] == [] and see(api, stored["plain"])["managers"] == []


@pytest.mark.req("R-046")
@after_upgrade
def test_closures_and_waiting_entries_are_unchanged_by_the_managers_upgrade(api, state):
    stored = state["large managers upgrade"]
    closures_are_as_they_were(api, stored)
    waiting_entries_are_as_they_were(api, stored)
    assert closure_view(ok(reopen(api, stored["closure"]))) == stored["closure"]


@pytest.mark.req("R-046")
@after_upgrade
def test_bookings_versions_and_series_are_unchanged_by_the_managers_upgrade(api, state):
    bookings_and_versions_are_as_they_were(api, state["large managers upgrade"])
    series_are_as_they_were(api, state["large managers upgrade"])


@pytest.mark.req("R-046")
@after_upgrade
def test_the_rules_and_the_waiting_list_still_work_after_the_managers_upgrade(api, state):
    rules_still_hold(api, state["large managers upgrade"])
    the_waiting_list_still_moves(api, state["large managers upgrade"])
