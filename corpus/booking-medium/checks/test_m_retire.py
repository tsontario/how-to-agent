"""R-027 and R-028: retiring a Resource."""

import pytest

from helpers import at, ok, refused
from medium import book, change, full, listed, move, repeat, retire, room, see, settings


@pytest.mark.req("R-027")
def test_a_resource_is_not_retired_until_it_is_retired(api):
    resource = room(api)
    assert resource["retired"] is False
    retired = ok(retire(api, resource))
    assert settings(retired) == {**settings(resource), "retired": True}
    assert settings(see(api, resource)) == settings(retired)


@pytest.mark.req("R-027")
def test_a_retired_resource_keeps_its_name(api):
    resource = room(api)
    ok(retire(api, resource))
    refused(api.post("/resources", json={"name": resource["name"]}), 409, "name_taken")
    refused(api.post("/resources", json={"name": resource["name"].upper()}), 409, "name_taken")


@pytest.mark.req("R-003", "R-027")
def test_the_list_leaves_out_retired_resources_unless_asked(api):
    kept, gone = room(api, "Kept"), room(api, "Gone")
    ok(retire(api, gone))
    plain = [resource["id"] for resource in ok(api.get("/resources"))]
    assert kept["id"] in plain and gone["id"] not in plain
    assert plain == [resource["id"] for resource in ok(api.get("/resources", params={"include_retired": "false"}))]
    everything = ok(api.get("/resources", params={"include_retired": "true"}))
    assert {kept["id"], gone["id"]} <= {resource["id"] for resource in everything}
    assert [resource["name"].lower() for resource in everything] == sorted(resource["name"].lower() for resource in everything)
    assert next(resource for resource in everything if resource["id"] == gone["id"])["retired"] is True


@pytest.mark.req("R-016", "R-027")
@pytest.mark.parametrize("value", ["yes", "1", "", "TRUE"])
def test_include_retired_must_be_true_or_false(api, value):
    refused(api.get("/resources", params={"include_retired": value}), 400, "invalid_request")


@pytest.mark.req("R-028")
def test_a_retired_resource_takes_no_more_bookings(api):
    resource = room(api)
    before = full(ok(book(api, resource, at(9), at(10)), 201))
    ok(retire(api, resource))
    refused(book(api, resource, at(11), at(12)), 409, "resource_retired")
    refused(repeat(api, resource, start=at(13), end=at(14)), 409, "resource_retired")
    assert listed(api, resource) == [before]


@pytest.mark.req("R-028")
def test_a_retired_resource_cannot_be_changed_or_retired_again(api):
    resource = room(api, opens="08:00", closes="18:00")
    retired = ok(retire(api, resource))
    refused(change(api, resource, opens="09:00"), 409, "resource_retired")
    refused(change(api, resource, daily_limit=2), 409, "resource_retired")
    refused(retire(api, resource), 409, "resource_retired")
    assert settings(see(api, resource)) == settings(retired)
    refused(retire(api, {"id": "no-such-resource"}), 404, "not_found")


@pytest.mark.req("R-028")
def test_bookings_on_a_retired_resource_stay_and_cannot_be_moved(api):
    resource = room(api)
    booking = full(ok(book(api, resource, at(9), at(10)), 201))
    ok(retire(api, resource))
    refused(move(api, booking, start=at(11), end=at(12)), 409, "resource_retired")
    refused(move(api, booking, end=at(10, 30)), 409, "resource_retired")
    refused(move(api, booking, title="New", start=at(11), end=at(12)), 409, "resource_retired")
    assert full(ok(api.get(f"/bookings/{booking['id']}"))) == booking
    assert listed(api, resource) == [booking]


@pytest.mark.req("R-028")
def test_bookings_on_a_retired_resource_can_be_retitled_and_cancelled(api):
    resource = room(api)
    booking = ok(book(api, resource, at(9), at(10)), 201)
    other = ok(book(api, resource, at(11), at(12), user="ben"), 201)
    ok(retire(api, resource))
    assert ok(move(api, booking, title="Farewell"))["title"] == "Farewell"
    assert ok(api.post(f"/bookings/{booking['id']}/cancel", user="ana"))["status"] == "cancelled"
    refused(api.post(f"/bookings/{other['id']}/cancel", user="ana"), 403, "forbidden")
    assert [entry["id"] for entry in listed(api, resource)] == [other["id"]]


@pytest.mark.req("R-038")
def test_a_retired_resource_has_no_availability(api):
    resource = room(api)
    ok(book(api, resource, at(9), at(10)), 201)
    assert api.free(resource, at(8), at(12)) != []
    ok(retire(api, resource))
    assert api.free(resource, at(8), at(12)) == []
    assert api.free(resource, at(0), at(0, day=31)) == []
    refused(api.get(f"/resources/{resource['id']}/availability", params={"from": at(8), "to": "soon"}), 422, "invalid_time")
