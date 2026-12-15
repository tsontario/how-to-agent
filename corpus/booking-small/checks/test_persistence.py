"""R-017: what is stored before the service stops is there when it starts again."""

import pytest

from helpers import at, booking_view, ok, refused


@pytest.mark.req("R-017")
def test_store_data_before_the_restart(api, state):
    room, hall = api.resource("Restart Room"), api.resource("Restart Hall")
    kept = api.booking(room, at(9), at(10), user="ana", title="Kept")
    dropped = api.cancel(api.booking(room, at(11), at(12), user="ben", title="Dropped"), user="ben")
    moved = api.booking(hall, at(9), at(10), user="cho")
    moved = booking_view(ok(api.patch(f"/bookings/{moved['id']}", user="cho",
                                      json={"title": "Moved", "start": at(13), "end": at(15)})))
    state["restart"] = {"resources": [room, hall], "bookings": [kept, dropped, moved]}


@pytest.mark.req("R-017")
@pytest.mark.phase("after_restart")
def test_resources_are_as_they_were(api, state):
    listed = api.resources()
    for resource in state["restart"]["resources"]:
        assert api.see_resource(resource) == resource
        assert resource in listed
        refused(api.post("/resources", json={"name": resource["name"].lower()}), 409, "name_taken")


@pytest.mark.req("R-017")
@pytest.mark.phase("after_restart")
def test_bookings_are_as_they_were(api, state):
    room, hall = state["restart"]["resources"]
    kept, dropped, moved = state["restart"]["bookings"]
    for booking in (kept, dropped, moved):
        assert api.see_booking(booking) == booking
    assert api.bookings(room, at(0), at(0, day=1), include_cancelled="true") == [kept, dropped]
    assert api.bookings(hall, at(0), at(0, day=1)) == [moved]


@pytest.mark.req("R-017")
@pytest.mark.phase("after_restart")
def test_stored_bookings_still_hold_their_intervals(api, state):
    room, hall = state["restart"]["resources"]
    for resource, start, end in ((room, at(9, 30), at(10, 30)), (hall, at(14), at(16))):
        response = api.post(f"/resources/{resource['id']}/bookings", user="dee",
                            json={"title": "Late", "start": start, "end": end})
        refused(response, 409, "conflict")
    api.booking(room, at(11), at(12), user="dee")
    api.booking(hall, at(9), at(10), user="dee")


@pytest.mark.req("R-017")
@pytest.mark.phase("after_restart")
def test_ids_from_before_are_not_given_out_again(api, state):
    old = {thing["id"] for kind in ("resources", "bookings") for thing in state["restart"][kind]}
    resource = api.resource()
    assert resource["id"] not in old
    assert api.booking(resource, at(9), at(10))["id"] not in old
