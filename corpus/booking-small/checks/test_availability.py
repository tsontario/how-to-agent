import pytest

from helpers import at, refused, spans


@pytest.mark.req("R-014")
def test_a_free_window_is_one_interval(api):
    assert api.free(api.resource(), at(8), at(12)) == spans((at(8), at(12)))


@pytest.mark.req("R-014")
@pytest.mark.parametrize("start,end", [(at(9), at(10)), (at(8), at(12))], ids=["exactly the window", "wider than the window"])
def test_a_fully_booked_window_gives_nothing(api, start, end):
    resource = api.resource()
    api.booking(resource, start, end)
    assert api.free(resource, at(9), at(10)) == []


@pytest.mark.req("R-014")
def test_the_gaps_between_bookings_are_returned_in_order(api):
    resource = api.resource()
    api.booking(resource, at(14), at(15), user="ben")
    api.booking(resource, at(9), at(10), user="ana")
    api.booking(resource, at(11), at(11, 15), user="cho")
    assert api.free(resource, at(8), at(16)) == spans(
        (at(8), at(9)), (at(10), at(11)), (at(11, 15), at(14)), (at(15), at(16)))


@pytest.mark.req("R-014")
def test_bookings_that_touch_leave_no_gap_between_them(api):
    resource = api.resource()
    api.booking(resource, at(9), at(10), user="ana")
    api.booking(resource, at(10), at(11), user="ben")
    assert api.free(resource, at(8), at(12)) == spans((at(8), at(9)), (at(11), at(12)))


@pytest.mark.req("R-014")
def test_bookings_that_cross_the_edges_of_the_window_are_cut_off(api):
    resource = api.resource()
    api.booking(resource, at(7), at(9))
    api.booking(resource, at(11), at(13))
    assert api.free(resource, at(8), at(12)) == spans((at(9), at(11)))


@pytest.mark.req("R-014")
def test_a_booking_at_the_start_of_the_window_leaves_no_empty_interval(api):
    resource = api.resource()
    api.booking(resource, at(8), at(9))
    api.booking(resource, at(11), at(12))
    assert api.free(resource, at(8), at(12)) == spans((at(9), at(11)))


@pytest.mark.req("R-014")
def test_cancelled_bookings_and_other_resources_do_not_count(api):
    resource = api.resource()
    api.cancel(api.booking(resource, at(9), at(10)))
    api.booking(api.resource(), at(10), at(11))
    assert api.free(resource, at(8), at(12)) == spans((at(8), at(12)))


@pytest.mark.req("R-014")
def test_a_window_need_not_sit_on_slot_boundaries(api):
    resource = api.resource()
    api.booking(resource, at(9), at(9, 30))
    assert api.free(resource, at(8, 7, 30), at(9, 52, 10)) == spans((at(8, 7, 30), at(9)), (at(9, 30), at(9, 52, 10)))


@pytest.mark.req("R-014")
def test_a_window_may_span_days(api):
    resource = api.resource()
    api.booking(resource, at(22), at(2, day=1))
    api.booking(resource, at(9, day=2), at(10, day=2))
    assert api.free(resource, at(0), at(0, day=31)) == spans(
        (at(0), at(22)), (at(2, day=1), at(9, day=2)), (at(10, day=2), at(0, day=31)))


@pytest.mark.req("R-014")
@pytest.mark.parametrize("start,end,code", [("soon", at(10), "invalid_time"),
                                            (at(9), at(10).replace("T", " "), "invalid_time"),
                                            (at(10), at(10), "invalid_interval"),
                                            (at(10), at(9), "invalid_interval"),
                                            (at(0), at(0, 0, 1, day=31), "invalid_interval")],
                         ids=["from in words", "to with a space", "empty window", "window backwards", "over 31 days"])
def test_a_bad_availability_window_is_refused(api, start, end, code):
    response = api.get(f"/resources/{api.resource()['id']}/availability", params={"from": start, "to": end})
    refused(response, 422, code)
