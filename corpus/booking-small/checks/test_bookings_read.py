import pytest

from helpers import at, refused


@pytest.mark.req("R-009")
def test_a_booking_can_be_fetched_by_id(api):
    booking = api.booking(api.resource(), at(9), at(10))
    assert api.see_booking(booking) == booking


@pytest.mark.req("R-009")
def test_a_cancelled_booking_can_still_be_fetched(api):
    booking = api.booking(api.resource(), at(9), at(10))
    api.cancel(booking)
    assert api.see_booking(booking) == {**booking, "status": "cancelled"}


@pytest.mark.req("R-010")
def test_bookings_are_listed_in_order_of_start(api):
    resource = api.resource()
    noon = api.booking(resource, at(12), at(13), user="ana")
    eight = api.booking(resource, at(8), at(9), user="ben")
    next_day = api.booking(resource, at(8, day=1), at(9, day=1), user="cho")
    ten = api.booking(resource, at(10), at(11), user="ana")
    assert api.bookings(resource, at(0), at(0, day=2)) == [eight, ten, noon, next_day]


WINDOWS = {
    "ends where the booking starts": (at(8), at(9), False),
    "starts where the booking ends": (at(10), at(11), False),
    "covers the booking": (at(0), at(0, day=1), True),
    "inside the booking": (at(9, 15), at(9, 30), True),
    "reaches one second into the booking": (at(8), at(9, 0, 1), True),
    "starts one second before the booking ends": (at(9, 59, 59), at(12, 7, 3), True),
    "ninety days long": (at(0, day=-20), at(0, day=70), True),
}


@pytest.mark.req("R-010")
@pytest.mark.parametrize("start,end,listed", WINDOWS.values(), ids=WINDOWS.keys())
def test_only_bookings_that_overlap_the_window_are_listed(api, start, end, listed):
    resource = api.resource()
    booking = api.booking(resource, at(9), at(10))
    assert api.bookings(resource, start, end) == ([booking] if listed else [])


@pytest.mark.req("R-010")
def test_bookings_of_other_resources_are_not_listed(api):
    resource = api.resource()
    api.booking(api.resource(), at(9), at(10))
    assert api.bookings(resource, at(0), at(0, day=1)) == []


@pytest.mark.req("R-010")
def test_cancelled_bookings_are_listed_only_when_asked_for(api):
    resource = api.resource()
    kept = api.booking(resource, at(9), at(10))
    dropped = api.cancel(api.booking(resource, at(11), at(12)))
    window = (at(0), at(0, day=1))
    assert api.bookings(resource, *window) == [kept]
    assert api.bookings(resource, *window, include_cancelled="false") == [kept]
    assert api.bookings(resource, *window, include_cancelled="true") == [kept, dropped]


@pytest.mark.req("R-010")
@pytest.mark.parametrize("start,end,code", [("yesterday", at(10), "invalid_time"),
                                            (at(9), at(10)[:10], "invalid_time"),
                                            (at(9), at(10).replace("Z", "+00:00"), "invalid_time"),
                                            (at(10), at(10), "invalid_interval"),
                                            (at(10), at(9), "invalid_interval")],
                         ids=["from in words", "to a date only", "to with an offset", "empty window", "window backwards"])
def test_a_bad_listing_window_is_refused(api, start, end, code):
    response = api.get(f"/resources/{api.resource()['id']}/bookings", params={"from": start, "to": end})
    refused(response, 422, code)
