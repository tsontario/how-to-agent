"""Requirement change 1: buffer time between Bookings."""

import pytest

from helpers import at, ok, refused, resource_view, spans, unique
from test_bookings_create import create, race

pytestmark = pytest.mark.since("buffer")


def set_buffer(api, resource, minutes):
    return api.patch(f"/resources/{resource['id']}", json={"buffer_minutes": minutes})


@pytest.mark.req("R-018")
def test_a_resource_has_no_buffer_unless_one_is_given(api):
    resource = api.resource()
    assert resource["buffer_minutes"] == 0
    assert api.see_resource(resource)["buffer_minutes"] == 0


@pytest.mark.req("R-018")
@pytest.mark.parametrize("minutes", [0, 15, 30, 45, 60])
def test_a_resource_can_be_created_with_a_buffer(api, minutes):
    resource = api.resource(buffer_minutes=minutes)
    assert resource["buffer_minutes"] == minutes
    assert api.see_resource(resource) == resource
    assert resource in api.resources()


@pytest.mark.req("R-018")
@pytest.mark.parametrize("minutes", [10, 20, 75, 90, -15, 1])
def test_a_buffer_that_is_not_allowed_is_refused(api, minutes):
    refused(api.post("/resources", json={"name": unique("Buffered"), "buffer_minutes": minutes}), 422, "invalid_buffer")


@pytest.mark.req("R-018")
@pytest.mark.parametrize("value", ["15", [15], {"minutes": 15}], ids=["a string", "a list", "an object"])
def test_a_buffer_that_is_not_a_number_is_refused(api, value):
    refused(api.post("/resources", json={"name": unique("Buffered"), "buffer_minutes": value}), 400, "invalid_request")


@pytest.mark.req("R-016", "R-018")
def test_buffer_refusals_keep_the_listed_order(api):
    taken = api.resource()["name"]
    refused(api.post("/resources", json={"name": " ", "buffer_minutes": "15"}), 400, "invalid_request")
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 20}), 422, "invalid_buffer")
    refused(api.post("/resources", json={"name": taken, "buffer_minutes": 15}), 409, "name_taken")
    refused(api.patch("/resources/no-such-resource", json={}), 404, "not_found")


GAPS = {
    "touching after": (at(10), at(11)),
    "touching before": (at(8), at(9)),
    "15 minutes after": (at(10, 15), at(11)),
    "15 minutes before": (at(8), at(8, 45)),
    "overlapping": (at(9, 30), at(10, 30)),
}


@pytest.mark.req("R-007")
@pytest.mark.parametrize("start,end", GAPS.values(), ids=GAPS.keys())
def test_a_booking_closer_than_the_buffer_is_refused(api, start, end):
    resource = api.resource(buffer_minutes=30)
    api.booking(resource, at(9), at(10), user="ana")
    refused(create(api, resource, user="ben", start=start, end=end), 409, "conflict")


@pytest.mark.req("R-007")
def test_a_booking_exactly_the_buffer_away_is_accepted(api):
    resource = api.resource(buffer_minutes=30)
    api.booking(resource, at(9), at(10), user="ana")
    assert create(api, resource, user="ben", start=at(10, 30), end=at(11)).status_code == 201
    assert create(api, resource, user="ben", start=at(8), end=at(8, 30)).status_code == 201


@pytest.mark.req("R-007")
def test_the_buffer_of_one_resource_does_not_reach_another(api):
    api.booking(api.resource(buffer_minutes=60), at(9), at(10))
    plain = api.resource()
    api.booking(plain, at(9), at(10))
    assert create(api, plain, start=at(10), end=at(11)).status_code == 201


@pytest.mark.req("R-007")
def test_a_cancelled_booking_keeps_no_buffer(api):
    resource = api.resource(buffer_minutes=60)
    api.cancel(api.booking(resource, at(9), at(10)))
    assert create(api, resource, start=at(10), end=at(11)).status_code == 201


@pytest.mark.req("R-008")
def test_only_one_of_many_requests_inside_the_buffer_succeeds(api):
    for day in range(5):
        resource = api.resource(buffer_minutes=15)
        # These two intervals only touch, so they conflict because of the buffer alone.
        intervals = [(at(9, day=day), at(10, day=day)), (at(10, day=day), at(11, day=day))] * 6
        responses = race(api, resource, intervals)
        assert sorted(response.status_code for response in responses) == [201] + [409] * 11
        assert len(api.bookings(resource, at(0, day=day), at(0, day=day + 1))) == 1


@pytest.mark.req("R-012")
def test_a_changed_booking_must_keep_the_buffer(api):
    resource = api.resource(buffer_minutes=30)
    api.booking(resource, at(9), at(10), user="ben")
    booking = api.booking(resource, at(13), at(14), user="ana")
    response = api.patch(f"/bookings/{booking['id']}", user="ana", json={"start": at(10, 15), "end": at(11)})
    refused(response, 409, "conflict")
    assert api.see_booking(booking) == booking
    assert api.patch(f"/bookings/{booking['id']}", user="ana", json={"start": at(10, 30), "end": at(11)}).status_code == 200
    assert api.patch(f"/bookings/{booking['id']}", user="ana", json={"start": at(10, 45)}).status_code == 200


@pytest.mark.req("R-014")
def test_availability_leaves_the_buffer_around_each_booking(api):
    resource = api.resource(buffer_minutes=15)
    api.booking(resource, at(9), at(10))
    assert api.free(resource, at(8), at(12)) == spans((at(8), at(8, 45)), (at(10, 15), at(12)))


@pytest.mark.req("R-014")
def test_buffers_that_meet_leave_no_gap(api):
    resource = api.resource(buffer_minutes=30)
    api.booking(resource, at(9), at(10), user="ana")
    api.booking(resource, at(10, 30), at(11), user="ben")
    assert api.free(resource, at(8), at(12)) == spans((at(8), at(8, 30)), (at(11, 30), at(12)))


@pytest.mark.req("R-014")
def test_the_buffer_of_a_booking_outside_the_window_still_counts(api):
    resource = api.resource(buffer_minutes=45)
    api.booking(resource, at(7), at(8))
    api.booking(resource, at(12, 30), at(13))
    assert api.free(resource, at(8), at(12)) == spans((at(8, 45), at(11, 45)))


@pytest.mark.req("R-019")
def test_a_buffer_can_be_changed(api):
    resource = api.resource(buffer_minutes=15)
    assert resource_view(ok(set_buffer(api, resource, 45))) == {**resource, "buffer_minutes": 45}
    assert api.see_resource(resource) == {**resource, "buffer_minutes": 45}
    assert resource_view(ok(set_buffer(api, resource, 0))) == {**resource, "buffer_minutes": 0}


@pytest.mark.req("R-019")
def test_a_bad_buffer_change_is_refused_and_changes_nothing(api):
    resource = api.resource(buffer_minutes=15)
    refused(set_buffer(api, resource, 20), 422, "invalid_buffer")
    refused(set_buffer(api, resource, "30"), 400, "invalid_request")
    refused(api.patch(f"/resources/{resource['id']}", json={}), 400, "invalid_request")
    refused(api.patch(f"/resources/{resource['id']}", json={"name": "Renamed"}), 400, "invalid_request")
    refused(api.patch("/resources/no-such-resource", json={"buffer_minutes": 30}), 404, "not_found")
    assert api.see_resource(resource) == resource


@pytest.mark.req("R-019")
def test_a_new_buffer_applies_to_bookings_made_afterwards(api):
    resource = api.resource()
    api.booking(resource, at(9), at(10), user="ana")
    set_buffer(api, resource, 30)
    refused(create(api, resource, user="ben", start=at(10), end=at(11)), 409, "conflict")
    assert create(api, resource, user="ben", start=at(10, 30), end=at(11)).status_code == 201
    set_buffer(api, resource, 0)
    assert create(api, resource, user="ben", start=at(10), end=at(10, 30)).status_code == 201


@pytest.mark.req("R-019")
def test_existing_bookings_stay_when_the_buffer_grows(api):
    resource = api.resource()
    first = api.booking(resource, at(9), at(10), user="ana")
    second = api.booking(resource, at(10), at(11), user="ben")
    set_buffer(api, resource, 60)
    assert api.bookings(resource, at(0), at(0, day=1)) == [first, second]
    assert api.free(resource, at(7), at(13)) == spans((at(7), at(8)), (at(12), at(13)))


@pytest.mark.req("R-019")
def test_a_new_buffer_applies_to_bookings_changed_afterwards(api):
    resource = api.resource()
    api.booking(resource, at(10), at(11), user="ben")
    booking = api.booking(resource, at(9), at(10), user="ana")
    set_buffer(api, resource, 30)
    assert api.patch(f"/bookings/{booking['id']}", user="ana", json={"title": "Renamed"}).status_code == 200
    refused(api.patch(f"/bookings/{booking['id']}", user="ana", json={"start": at(8, 45), "end": at(9, 45)}), 409, "conflict")
    assert api.patch(f"/bookings/{booking['id']}", user="ana", json={"start": at(8, 30), "end": at(9, 30)}).status_code == 200


@pytest.mark.req("R-017")
def test_store_a_buffer_before_the_restart(api, state):
    resource = api.resource("Restart Studio", buffer_minutes=45)
    set_buffer(api, resource, 30)
    state["restart_buffer"] = {"resource": {**resource, "buffer_minutes": 30},
                               "booking": api.booking(resource, at(9), at(10), user="ana")}


@pytest.mark.req("R-017")
@pytest.mark.phase("after_restart")
def test_a_buffer_is_as_it_was(api, state):
    resource = state["restart_buffer"]["resource"]
    assert api.see_resource(resource) == resource
    refused(create(api, resource, user="ben", start=at(10, 15), end=at(11)), 409, "conflict")
    assert create(api, resource, user="ben", start=at(10, 30), end=at(11)).status_code == 201
