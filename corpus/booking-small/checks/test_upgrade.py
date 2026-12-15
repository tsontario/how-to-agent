"""R-020: data stored by the build before the buffer change is still there after it.

The first check runs against the build as it stood when the previous Step ended.
The others run against the new build, started on the same stored data.
"""

import pytest

from helpers import at, booking_view, ok, refused, spans

pytestmark = [pytest.mark.since("buffer"), pytest.mark.req("R-020")]
after_upgrade = pytest.mark.phase("after_upgrade")


@pytest.mark.phase("before_upgrade")
def test_store_data_before_the_upgrade(api, state):
    room, hall = api.resource("Upgrade Room"), api.resource("Upgrade Hall")
    kept = api.booking(room, at(9), at(10), user="ana", title="Kept")
    dropped = api.cancel(api.booking(room, at(11), at(12), user="ben", title="Dropped"), user="ben")
    moved = api.booking(hall, at(9), at(10), user="cho")
    moved = booking_view(ok(api.patch(f"/bookings/{moved['id']}", user="cho",
                                      json={"title": "Moved", "start": at(13), "end": at(15)})))
    state["upgrade"] = {"resources": [room, hall], "bookings": [kept, dropped, moved]}


@after_upgrade
def test_old_resources_are_unchanged_and_have_no_buffer(api, state):
    listed = api.resources()
    for old in state["upgrade"]["resources"]:
        expected = {"id": old["id"], "name": old["name"], "buffer_minutes": 0}
        assert api.see_resource(old) == expected
        assert expected in listed
        refused(api.post("/resources", json={"name": old["name"]}), 409, "name_taken")


@after_upgrade
def test_old_bookings_are_unchanged(api, state):
    room, hall = state["upgrade"]["resources"]
    kept, dropped, moved = state["upgrade"]["bookings"]
    for booking in (kept, dropped, moved):
        assert api.see_booking(booking) == booking
    assert api.bookings(room, at(0), at(0, day=1), include_cancelled="true") == [kept, dropped]
    assert api.bookings(hall, at(0), at(0, day=1)) == [moved]
    assert api.free(room, at(8), at(12)) == spans((at(8), at(9)), (at(10), at(12)))


@after_upgrade
def test_old_bookings_still_hold_their_intervals_with_no_buffer(api, state):
    room, hall = state["upgrade"]["resources"]
    refused(api.post(f"/resources/{room['id']}/bookings", user="dee",
                     json={"title": "Late", "start": at(9, 30), "end": at(10, 30)}), 409, "conflict")
    api.booking(room, at(10), at(11), user="dee")
    api.booking(hall, at(12), at(13), user="dee")


@after_upgrade
def test_old_bookings_still_belong_to_their_users(api, state):
    kept = state["upgrade"]["bookings"][0]
    refused(api.post(f"/bookings/{kept['id']}/cancel", user="ben"), 403, "forbidden")
    assert api.patch(f"/bookings/{kept['id']}", user="ana", json={"title": "Still mine"}).status_code == 200
    assert api.cancel(kept, user="ana")["status"] == "cancelled"


@after_upgrade
def test_ids_from_before_the_upgrade_are_not_given_out_again(api, state):
    old = {thing["id"] for kind in ("resources", "bookings") for thing in state["upgrade"][kind]}
    resource = api.resource()
    assert resource["id"] not in old
    assert api.booking(resource, at(9), at(10))["id"] not in old
