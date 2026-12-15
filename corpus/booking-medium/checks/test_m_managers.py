"""Requirement change 2: managers."""

import pytest

from helpers import at, ok, refused, unique
from medium import actions, book, change, full, history, listed, move, repeat, retire, room, see, settings
from test_m_persistence import (rules_still_hold, series_and_histories_are_as_they_were, settings_are_as_they_were, store,
                                used_keys_still_count)

pytestmark = pytest.mark.since("managers")
after_upgrade = pytest.mark.phase("after_upgrade")


@pytest.mark.req("R-044")
def test_a_resource_has_no_managers_unless_some_are_given(api):
    assert room(api)["managers"] == []
    managed = room(api, managers=["mia", "max", "Mia"])
    assert managed["managers"] == ["mia", "max", "Mia"]
    assert see(api, managed)["managers"] == ["mia", "max", "Mia"]
    assert next(entry for entry in ok(api.get("/resources")) if entry["id"] == managed["id"])["managers"] == ["mia", "max", "Mia"]
    assert len(room(api, managers=[f"manager-{n}" for n in range(20)])["managers"]) == 20
    assert room(api, managers=["m" * 100])["managers"] == ["m" * 100]


BAD_MANAGERS = {
    "the same id twice": ["mia", "max", "mia"], "21 ids": [f"manager-{n}" for n in range(21)], "an empty id": ["mia", ""],
    "an id of spaces": ["   "], "space before": [" mia"], "space after": ["mia "], "101 characters": ["m" * 101],
}


@pytest.mark.req("R-044")
@pytest.mark.parametrize("managers", BAD_MANAGERS.values(), ids=BAD_MANAGERS.keys())
def test_a_bad_list_of_managers_is_refused(api, managers):
    name = unique("Managed")
    refused(api.post("/resources", json={"name": name, "managers": managers}), 422, "invalid_managers")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]
    resource = room(api, managers=["mia"])
    refused(change(api, resource, user="mia", managers=managers), 422, "invalid_managers")
    assert see(api, resource)["managers"] == ["mia"]


@pytest.mark.req("R-016", "R-044")
@pytest.mark.parametrize("managers", ["mia", {"mia": True}, [1, 2], ["mia", None], None],
                         ids=["a string", "an object", "numbers", "a null inside", "null"])
def test_managers_must_be_a_list_of_strings(api, managers):
    refused(api.post("/resources", json={"name": unique("Managed"), "managers": managers}), 400, "invalid_request")
    refused(change(api, room(api), managers=managers), 400, "invalid_request")


@pytest.mark.req("R-044")
def test_the_list_of_managers_is_replaced_whole(api):
    resource = room(api, managers=["mia", "max"], daily_limit=2)
    after = ok(change(api, resource, user="max", managers=["zoe", "max"]))
    assert after["managers"] == ["zoe", "max"]
    assert settings(after) == settings(resource)
    assert ok(change(api, resource, user="zoe", daily_limit=3))["managers"] == ["zoe", "max"]
    refused(change(api, resource, user="mia", daily_limit=4), 403, "forbidden")


@pytest.mark.req("R-015", "R-045")
def test_only_a_manager_can_change_a_resource_that_has_managers(api):
    resource = room(api, managers=["mia", "max"])
    refused(change(api, resource, daily_limit=2), 401, "user_required")
    refused(change(api, resource, user="", daily_limit=2), 401, "user_required")
    refused(change(api, resource, user="ana", daily_limit=2), 403, "forbidden")
    refused(change(api, resource, user="MIA", daily_limit=2), 403, "forbidden")
    refused(change(api, resource, user="ana", managers=["ana"]), 403, "forbidden")
    assert settings(see(api, resource)) == settings(resource) and see(api, resource)["managers"] == ["mia", "max"]
    assert ok(change(api, resource, user="max", opens="08:00", closes="18:00"))["opens"] == "08:00"
    assert ok(change(api, resource, user="mia", buffer_minutes=15))["buffer_minutes"] == 15


@pytest.mark.req("R-015", "R-045")
def test_only_a_manager_can_retire_a_resource_that_has_managers(api):
    resource = room(api, managers=["mia"])
    refused(retire(api, resource), 401, "user_required")
    refused(retire(api, resource, user="ana"), 403, "forbidden")
    assert see(api, resource)["retired"] is False
    assert ok(retire(api, resource, user="mia"))["retired"] is True
    refused(retire(api, resource, user="ana"), 403, "forbidden")
    refused(retire(api, resource, user="mia"), 409, "resource_retired")
    refused(change(api, resource, user="mia", managers=[]), 409, "resource_retired")


@pytest.mark.req("R-045")
def test_a_resource_with_no_managers_is_open_to_anyone_as_before(api):
    resource = room(api)
    assert ok(change(api, resource, daily_limit=2))["daily_limit"] == 2
    assert ok(change(api, resource, user="ana", daily_limit=3))["daily_limit"] == 3
    assert ok(change(api, resource, managers=["mia"]))["managers"] == ["mia"]
    refused(change(api, resource, user="ana", daily_limit=4), 403, "forbidden")
    assert ok(change(api, resource, user="mia", managers=[]))["managers"] == []
    assert ok(change(api, resource, daily_limit=5))["daily_limit"] == 5
    assert ok(retire(api, resource))["retired"] is True


@pytest.mark.req("R-045")
def test_who_may_change_a_resource_is_decided_by_the_list_before_the_request(api):
    resource = room(api, managers=["mia"])
    assert ok(change(api, resource, user="mia", managers=["max"]))["managers"] == ["max"]
    refused(change(api, resource, user="mia", managers=["mia"]), 403, "forbidden")
    assert see(api, resource)["managers"] == ["max"]


@pytest.mark.req("R-015", "R-016", "R-045")
def test_manager_refusals_keep_the_listed_order(api):
    resource = room(api, managers=["mia"])
    refused(api.patch("/resources/no-such-resource", json={}), 404, "not_found")
    refused(api.post("/resources/no-such-resource/retire"), 404, "not_found")
    refused(change(api, resource), 401, "user_required")
    refused(change(api, resource, user="ana"), 400, "invalid_request")
    refused(change(api, resource, user="ana", daily_limit="many"), 400, "invalid_request")
    refused(change(api, resource, user="ana", daily_limit=99), 403, "forbidden")
    refused(change(api, resource, user="mia", daily_limit=99, buffer_minutes=20, managers=["a", "a"]), 422, "invalid_limit")
    refused(change(api, resource, user="mia", buffer_minutes=20, managers=["a", "a"]), 422, "invalid_buffer")
    refused(change(api, resource, user="mia", managers=["a", "a"]), 422, "invalid_managers")
    taken = see(api, resource)["name"]
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 20, "managers": [""]}), 422, "invalid_buffer")
    refused(api.post("/resources", json={"name": taken, "managers": [""]}), 422, "invalid_managers")
    refused(api.post("/resources", json={"name": taken, "managers": ["mia"]}), 409, "name_taken")


@pytest.mark.req("R-013")
def test_a_manager_can_cancel_any_booking_on_the_resource(api):
    resource = room(api, managers=["mia"])
    booking = ok(book(api, resource, at(9), at(10), user="ana"), 201)
    cancelled = ok(api.post(f"/bookings/{booking['id']}/cancel", user="mia"))
    assert full(cancelled) == {**full(booking), "status": "cancelled"}
    assert listed(api, resource) == []
    last = history(api, booking)[-1]
    assert (last["action"], last["by"]) == ("cancelled", "mia")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="mia"), 409, "already_cancelled")


@pytest.mark.req("R-013")
def test_a_manager_cannot_change_a_booking_of_someone_else(api):
    resource = room(api, managers=["mia"])
    booking = full(ok(book(api, resource, at(9), at(10), user="ana"), 201))
    refused(move(api, booking, user="mia", title="Taken over"), 403, "forbidden")
    refused(move(api, booking, user="mia", start=at(11), end=at(12)), 403, "forbidden")
    assert listed(api, resource) == [booking]
    own = ok(book(api, resource, at(11), at(12), user="mia"), 201)
    assert ok(move(api, own, user="mia", title="Mine"))["title"] == "Mine"


@pytest.mark.req("R-013")
def test_others_still_cannot_cancel_a_booking(api):
    resource, elsewhere = room(api, managers=["mia"]), room(api, managers=["max"])
    booking = full(ok(book(api, resource, at(9), at(10), user="ana"), 201))
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ben"), 403, "forbidden")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="max"), 403, "forbidden")
    refused(api.post(f"/bookings/{booking['id']}/cancel"), 401, "user_required")
    assert listed(api, resource) == [booking]
    ok(change(api, resource, user="mia", managers=["zoe"]))
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="mia"), 403, "forbidden")
    assert ok(api.post(f"/bookings/{booking['id']}/cancel", user="zoe"))["status"] == "cancelled"
    other = ok(book(api, elsewhere, at(9), at(10), user="ana"), 201)
    assert ok(api.post(f"/bookings/{other['id']}/cancel", user="ana"))["status"] == "cancelled"


@pytest.mark.req("R-013", "R-028")
def test_a_manager_can_cancel_bookings_on_a_retired_resource(api):
    resource = room(api, managers=["mia"])
    booking = ok(book(api, resource, at(9), at(10), user="ana"), 201)
    ok(retire(api, resource, user="mia"))
    assert ok(api.post(f"/bookings/{booking['id']}/cancel", user="mia"))["status"] == "cancelled"


@pytest.mark.req("R-033")
def test_a_manager_can_cancel_a_series_on_the_resource(api):
    resource = room(api, managers=["mia"])
    series = ok(repeat(api, resource, user="ana", count=3), 201)
    refused(api.post(f"/series/{series['id']}/cancel", user="ben"), 403, "forbidden")
    after = ok(api.post(f"/series/{series['id']}/cancel", user="mia"))
    assert [booking["status"] for booking in after["bookings"]] == ["cancelled"] * 3
    for booking in series["bookings"]:
        assert actions(api, booking) == ["created", "cancelled"]
        assert history(api, booking)[-1]["by"] == "mia"
    assert listed(api, resource) == []


@pytest.mark.req("R-033")
def test_the_user_of_a_series_can_still_cancel_it(api):
    resource = room(api, managers=["mia"])
    series = ok(repeat(api, resource, user="ana", count=2), 201)
    refused(api.post(f"/series/{series['id']}/cancel"), 401, "user_required")
    after = ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert [booking["status"] for booking in after["bookings"]] == ["cancelled"] * 2
    assert history(api, series["bookings"][0])[-1]["by"] == "ana"


@pytest.mark.req("R-046")
@pytest.mark.phase("before_upgrade")
def test_store_data_before_managers_arrive(api, state):
    stored = store(api)
    stored["buffered"] = room(api, "Kept Buffered", buffer_minutes=45)
    state["managers upgrade"] = stored


@pytest.mark.req("R-046")
@after_upgrade
def test_old_resources_are_unchanged_and_have_no_managers(api, state):
    stored = state["managers upgrade"]
    settings_are_as_they_were(api, stored)
    for name in ("timed", "gone", "plain", "buffered"):
        assert see(api, stored[name])["managers"] == []
    assert see(api, stored["buffered"])["buffer_minutes"] == 45
    assert ok(change(api, stored["plain"], daily_limit=7))["daily_limit"] == 7


@pytest.mark.req("R-046")
@after_upgrade
def test_everything_else_is_unchanged_by_the_managers_upgrade(api, state):
    stored = state["managers upgrade"]
    rules_still_hold(api, stored)
    series_and_histories_are_as_they_were(api, stored)
    used_keys_still_count(api, stored)
