"""R-063 to R-069: Closures."""

import pytest

from helpers import ID, at, ok, refused, spans
from large import alter, call_off, close, closure_view, closures, family, fetch, free_in, held, ids, label, reopen, reserve, whole
from medium import change, next_free, retire, room, someone, together


@pytest.mark.req("R-063")
def test_a_closure_can_be_added_to_a_resource(api):
    resource = room(api)
    closure = ok(close(api, resource, at(9), at(17), title="  Repairs  "), 201)
    assert ID.match(closure["id"])
    assert closure_view(closure) == {"id": closure["id"], "resource_id": resource["id"], "title": "Repairs", "start": at(9), "end": at(17)}
    month = ok(close(api, resource, at(0, day=2), at(0, day=33)), 201)
    past = ok(close(api, resource, at(9, day=-60), at(10, day=-60)), 201)
    over = ok(close(api, resource, at(12), at(20), title="Painting"), 201)
    assert len({closure["id"], month["id"], past["id"], over["id"]}) == 4
    assert closures(api, resource) == [closure_view(found) for found in (past, closure, over, month)]


BAD_CLOSURES = {
    "an empty title": ({"title": "   "}, "invalid_title"), "a title of 201 characters": ({"title": "t" * 201}, "invalid_title"),
    "a start that is no instant": ({"start": "noon"}, "invalid_time"), "an end with no Z": ({"end": at(10)[:-1]}, "invalid_time"),
    "a start off the slot boundaries": ({"start": at(9, 5)}, "invalid_interval"), "an end before the start": ({"end": at(8)}, "invalid_interval"),
    "an end at the start": ({"end": at(9)}, "invalid_interval"), "more than 31 days": ({"end": at(9, 15, day=31)}, "invalid_interval"),
}


@pytest.mark.req("R-063")
@pytest.mark.parametrize("fields,code", BAD_CLOSURES.values(), ids=BAD_CLOSURES.keys())
def test_a_bad_closure_is_refused(api, fields, code):
    resource = room(api)
    body = {"title": "Repairs", "start": at(9), "end": at(10), **fields}
    refused(api.post(f"/resources/{resource['id']}/closures", json=body), 422, code)
    assert closures(api, resource) == []
    assert ok(reserve(api, resource, at(9), at(10)), 201)["status"] == "active"


@pytest.mark.req("R-016", "R-063")
def test_a_closure_needs_a_resource_that_takes_bookings_and_a_request_of_the_right_shape(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/closures"
    refused(api.post("/resources/no-such-resource/closures", json={"title": "Repairs", "start": at(9), "end": at(10)}), 404, "not_found")
    refused(api.post(path, json={"title": "Repairs", "start": at(9)}), 400, "invalid_request")
    refused(api.post(path, json={"title": 5, "start": at(9), "end": at(10)}), 400, "invalid_request")
    refused(api.post(path, json=[at(9), at(10)]), 400, "invalid_request")
    assert closures(api, resource) == []
    ok(retire(api, resource))
    refused(close(api, resource), 409, "resource_retired")
    refused(api.post(path, json={"title": "Repairs"}), 400, "invalid_request")
    assert closures(api, resource) == []


@pytest.mark.req("R-064")
def test_a_closure_cannot_be_put_over_a_booking(api):
    resource, other = room(api), room(api)
    booking = ok(reserve(api, resource, at(9), at(10)), 201)
    refused(close(api, resource, at(8), at(12)), 409, "conflict")
    refused(close(api, resource, at(9, 45), at(11)), 409, "conflict")
    refused(close(api, resource, at(9, 15), at(9, 30)), 409, "conflict")
    assert closures(api, resource) == []
    assert ok(close(api, resource, at(10), at(12)), 201)["start"] == at(10)
    assert ok(close(api, resource, at(7), at(9)), 201)["end"] == at(9)
    assert ok(close(api, other, at(8), at(12)), 201)["resource_id"] == other["id"]
    ok(call_off(api, booking))
    assert ok(close(api, resource, at(9), at(10)), 201)["start"] == at(9)


@pytest.mark.req("R-065")
def test_a_booking_cannot_overlap_a_closure(api):
    resource, other = room(api), room(api)
    ok(close(api, resource, at(12), at(14)), 201)
    refused(reserve(api, resource, at(13), at(15)), 422, "closed")
    refused(reserve(api, resource, at(11), at(12, 15)), 422, "closed")
    refused(reserve(api, resource, at(11), at(15)), 422, "closed")
    refused(reserve(api, resource, at(12, 30), at(13)), 422, "closed")
    assert held(api, resource) == []
    assert ok(reserve(api, resource, at(11), at(12)), 201)["end"] == at(12)
    assert ok(reserve(api, resource, at(14), at(15)), 201)["start"] == at(14)
    assert ok(reserve(api, other, at(12), at(14)), 201)["resource_id"] == other["id"]


@pytest.mark.req("R-065")
def test_a_change_cannot_take_a_booking_into_a_closure(api):
    resource = room(api)
    ok(close(api, resource, at(12), at(14)), 201)
    booking = whole(ok(reserve(api, resource, at(10), at(11)), 201))
    refused(alter(api, booking, end=at(12, 30)), 422, "closed")
    refused(alter(api, booking, start=at(13), end=at(14)), 422, "closed")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, end=at(12)))["end"] == at(12)
    assert ok(alter(api, booking, title="Still here"))["title"] == "Still here"


@pytest.mark.req("R-066")
def test_closures_can_be_fetched_and_listed(api):
    resource, other = room(api), room(api)
    late = closure_view(ok(close(api, resource, at(15), at(16), title="Cleaning"), 201))
    early = closure_view(ok(close(api, resource, at(9), at(10)), 201))
    tomorrow = closure_view(ok(close(api, resource, at(9, day=1), at(10, day=1)), 201))
    elsewhere = closure_view(ok(close(api, other, at(9), at(10)), 201))
    assert closure_view(ok(api.get(f"/closures/{late['id']}"))) == late
    assert closures(api, resource, at(0), at(0, day=1)) == [early, late]
    assert closures(api, resource, at(0), at(0, day=2)) == [early, late, tomorrow]
    assert closures(api, resource, at(10), at(15)) == []
    assert closures(api, resource, at(9, 59, 59), at(15, 0, 1)) == [early, late]
    assert closures(api, other) == [elsewhere]
    assert closures(api, room(api)) == []


@pytest.mark.req("R-016", "R-066")
def test_a_bad_request_for_closures_is_refused(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/closures"
    refused(api.get("/closures/no-such-closure"), 404, "not_found")
    refused(api.get("/resources/no-such-resource/closures", params={"from": at(0), "to": at(1)}), 404, "not_found")
    refused(api.get(path, params={"from": at(0)}), 400, "invalid_request")
    refused(api.get(path, params={"from": "noon", "to": at(1)}), 422, "invalid_time")
    refused(api.get(path, params={"from": at(1), "to": at(1)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(2), "to": at(1)}), 422, "invalid_interval")


@pytest.mark.req("R-067")
def test_a_removed_closure_is_gone(api):
    resource = room(api)
    closure = closure_view(ok(close(api, resource, at(9), at(12)), 201))
    kept = closure_view(ok(close(api, resource, at(14), at(15)), 201))
    assert closure_view(ok(reopen(api, closure))) == closure
    refused(api.get(f"/closures/{closure['id']}"), 404, "not_found")
    refused(reopen(api, closure), 404, "not_found")
    assert closures(api, resource) == [kept]
    assert ok(reserve(api, resource, at(9), at(10)), 201)["status"] == "active"
    refused(reserve(api, resource, at(14), at(15)), 422, "closed")
    refused(reopen(api, {"id": "no-such-closure"}), 404, "not_found")


@pytest.mark.req("R-067")
def test_a_closure_can_be_removed_from_a_retired_resource(api):
    resource = room(api)
    closure = closure_view(ok(close(api, resource), 201))
    ok(retire(api, resource))
    assert closure_view(ok(api.get(f"/closures/{closure['id']}"))) == closure
    assert closure_view(ok(reopen(api, closure))) == closure
    assert closures(api, resource) == []


@pytest.mark.req("R-068")
def test_availability_leaves_out_closures(api):
    resource = room(api)
    ok(close(api, resource, at(10), at(12)), 201)
    ok(reserve(api, resource, at(13), at(14)), 201)
    assert api.free(resource, at(8), at(16)) == spans((at(8), at(10)), (at(12), at(13)), (at(14), at(16)))
    ok(close(api, resource, at(14), at(15)), 201)
    ok(close(api, resource, at(11), at(12, 30)), 201)
    assert api.free(resource, at(8), at(16)) == spans((at(8), at(10)), (at(12, 30), at(13)), (at(15), at(16)))
    assert api.free(resource, at(10), at(12)) == []
    ok(change(api, resource, opens="09:00", closes="15:30"))
    assert api.free(resource, at(8), at(16)) == spans((at(9), at(10)), (at(12, 30), at(13)), (at(15), at(15, 30)))


@pytest.mark.req("R-068")
def test_the_next_free_slot_passes_over_closures(api):
    resource = room(api)
    ok(close(api, resource, at(9), at(12)), 201)
    assert next_free(api, resource, at(8), 60) == {"start": at(8), "end": at(9)}
    assert next_free(api, resource, at(8, 15), 60) == {"start": at(12), "end": at(13)}
    assert next_free(api, resource, at(10), 15) == {"start": at(12), "end": at(12, 15)}
    ok(reserve(api, resource, at(12), at(13)), 201)
    assert next_free(api, resource, at(8, 15), 60) == {"start": at(13), "end": at(14)}


@pytest.mark.req("R-068")
def test_free_resources_pass_over_those_that_are_closed(api):
    group = label("wing")
    shut, free = family(api, 2, group=group)
    ok(close(api, shut, at(9), at(10)), 201)
    assert free_in(api, at(9), at(10), group=group) == ids([free])
    assert free_in(api, at(9, 45), at(10, 45), group=group) == ids([free])
    assert free_in(api, at(10), at(11), group=group) == ids([shut, free])


@pytest.mark.req("R-069")
def test_a_closure_and_bookings_made_together_never_overlap(api):
    for _ in range(6):
        resource = room(api)
        calls = [lambda: close(api, resource, at(9), at(17))]
        calls += [lambda hour=hour: reserve(api, resource, at(hour), at(hour + 1), user=someone()) for hour in range(9, 17)]
        closure, *bookings = together(calls)
        if closure.status_code == 201:
            for response in bookings:
                refused(response, 422, "closed")
            assert held(api, resource) == []
            assert len(closures(api, resource)) == 1
        else:
            refused(closure, 409, "conflict")
            assert closures(api, resource) == []
            assert len(held(api, resource)) == sum(response.status_code == 201 for response in bookings) > 0
