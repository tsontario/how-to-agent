"""R-021 to R-023 and R-038: opening hours."""

import pytest

from helpers import at, ok, refused, spans, unique
from medium import book, change, full, listed, move, room, see, settings


@pytest.mark.req("R-021")
def test_a_resource_is_always_open_unless_hours_are_given(api):
    plain = room(api)
    assert (plain["opens"], plain["closes"]) == (None, None)
    timed = room(api, opens="08:00", closes="18:00")
    assert (timed["opens"], timed["closes"]) == ("08:00", "18:00")
    assert settings(see(api, timed)) == settings(timed)
    assert settings(timed) in [settings(resource) for resource in ok(api.get("/resources"))]


@pytest.mark.req("R-021")
def test_the_day_can_be_open_from_midnight_to_midnight(api):
    whole = room(api, opens="00:00", closes="24:00")
    assert (whole["opens"], whole["closes"]) == ("00:00", "24:00")
    late = room(api, opens="23:45", closes="24:00")
    assert (late["opens"], late["closes"]) == ("23:45", "24:00")


BAD_HOURS = {
    "closes before opens": {"opens": "18:00", "closes": "08:00"},
    "closes when it opens": {"opens": "09:00", "closes": "09:00"},
    "opens only": {"opens": "08:00"},
    "closes only": {"closes": "18:00"},
    "one is null": {"opens": "08:00", "closes": None},
    "no leading zero": {"opens": "8:00", "closes": "18:00"},
    "off the quarter hour": {"opens": "08:10", "closes": "18:00"},
    "with seconds": {"opens": "08:00:00", "closes": "18:00"},
    "hour 25": {"opens": "08:00", "closes": "25:00"},
    "opens at 24:00": {"opens": "24:00", "closes": "24:00"},
    "past the end of the day": {"opens": "08:00", "closes": "24:15"},
    "words": {"opens": "morning", "closes": "evening"},
}


@pytest.mark.req("R-021")
@pytest.mark.parametrize("hours", BAD_HOURS.values(), ids=BAD_HOURS.keys())
def test_bad_hours_are_refused_when_creating(api, hours):
    name = unique("Hours")
    refused(api.post("/resources", json={"name": name, **hours}), 422, "invalid_hours")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]


@pytest.mark.req("R-016", "R-021")
@pytest.mark.parametrize("value", [8, ["08:00"], {"hour": 8}, True], ids=["a number", "a list", "an object", "a boolean"])
def test_hours_of_the_wrong_type_are_refused(api, value):
    refused(api.post("/resources", json={"name": unique("Hours"), "opens": value, "closes": "18:00"}), 400, "invalid_request")
    refused(change(api, room(api), opens="08:00", closes=value), 400, "invalid_request")


@pytest.mark.req("R-021")
def test_hours_can_be_changed_one_at_a_time_or_together(api):
    resource = room(api, opens="08:00", closes="18:00")
    assert ok(change(api, resource, closes="20:00"))["closes"] == "20:00"
    assert ok(change(api, resource, opens="10:00"))["opens"] == "10:00"
    after = ok(change(api, resource, opens="06:00", closes="12:00"))
    assert settings(after) == {**settings(resource), "opens": "06:00", "closes": "12:00"}
    assert settings(see(api, resource)) == settings(after)
    cleared = ok(change(api, resource, opens=None, closes=None))
    assert (cleared["opens"], cleared["closes"]) == (None, None)


@pytest.mark.req("R-021")
def test_a_change_must_leave_valid_hours_and_otherwise_changes_nothing(api):
    resource = room(api, opens="08:00", closes="18:00")
    refused(change(api, resource, opens="19:00"), 422, "invalid_hours")
    refused(change(api, resource, closes="08:00"), 422, "invalid_hours")
    refused(change(api, resource, opens=None), 422, "invalid_hours")
    refused(change(api, resource, closes="6pm"), 422, "invalid_hours")
    assert settings(see(api, resource)) == settings(resource)
    plain = room(api)
    refused(change(api, plain, opens="08:00"), 422, "invalid_hours")
    assert settings(see(api, plain)) == settings(plain)


@pytest.mark.req("R-016", "R-021")
def test_a_resource_change_must_name_something_it_can_change(api):
    resource = room(api)
    refused(change(api, resource), 400, "invalid_request")
    refused(change(api, resource, name="Renamed", retired=True, id="other"), 400, "invalid_request")
    refused(api.patch(f"/resources/{resource['id']}", json=["opens"]), 400, "invalid_request")
    refused(api.patch("/resources/no-such-resource", json={"opens": None, "closes": None}), 404, "not_found")
    assert settings(see(api, resource)) == settings(resource)


@pytest.mark.req("R-022")
def test_a_booking_inside_the_hours_is_accepted_up_to_both_edges(api):
    resource = room(api, opens="08:00", closes="18:00")
    assert book(api, resource, at(8), at(9)).status_code == 201
    assert book(api, resource, at(17), at(18)).status_code == 201
    assert book(api, resource, at(10), at(16)).status_code == 201


OUTSIDE = {
    "before opening": (at(6), at(7)),
    "after closing": (at(19), at(20)),
    "across opening": (at(7, 45), at(9)),
    "across closing": (at(17), at(18, 15)),
    "ending at opening": (at(7), at(8)),
    "starting at closing": (at(18), at(19)),
    "across midnight": (at(23), at(1, day=1)),
}


@pytest.mark.req("R-022")
@pytest.mark.parametrize("start,end", OUTSIDE.values(), ids=OUTSIDE.keys())
def test_a_booking_outside_the_hours_is_refused(api, start, end):
    resource = room(api, opens="08:00", closes="18:00")
    refused(book(api, resource, start, end), 422, "outside_hours")
    assert listed(api, resource) == []


@pytest.mark.req("R-022")
def test_a_booking_must_fit_in_the_hours_of_one_day(api):
    late = room(api, opens="16:00", closes="24:00")
    assert book(api, late, at(22), at(0, day=1)).status_code == 201
    refused(book(api, late, at(23), at(1, day=1)), 422, "outside_hours")
    whole = room(api, opens="00:00", closes="24:00")
    assert book(api, whole, at(0), at(8)).status_code == 201
    assert book(api, whole, at(16), at(0, day=1)).status_code == 201
    refused(book(api, whole, at(22, day=1), at(2, day=2)), 422, "outside_hours")
    always = room(api)
    assert book(api, always, at(22, day=1), at(2, day=2)).status_code == 201


@pytest.mark.req("R-012", "R-022")
def test_a_booking_cannot_be_moved_outside_the_hours(api):
    resource = room(api, opens="08:00", closes="18:00")
    booking = full(ok(book(api, resource, at(9), at(10)), 201))
    refused(move(api, booking, start=at(7), end=at(8)), 422, "outside_hours")
    refused(move(api, booking, start=at(17), end=at(18, 15)), 422, "outside_hours")
    assert listed(api, resource) == [booking]
    moved = full(ok(move(api, booking, start=at(16), end=at(18))))
    assert (moved["start"], moved["end"]) == (at(16), at(18))


@pytest.mark.req("R-023")
def test_changing_the_hours_leaves_bookings_as_they_are(api):
    resource = room(api, opens="08:00", closes="18:00")
    early = full(ok(book(api, resource, at(8), at(9)), 201))
    late = full(ok(book(api, resource, at(17), at(18), user="ben"), 201))
    ok(change(api, resource, opens="10:00", closes="16:00"))
    assert listed(api, resource) == [early, late]
    assert full(ok(api.get(f"/bookings/{early['id']}"))) == early
    refused(book(api, resource, at(12), at(17), user="cho"), 422, "outside_hours")


@pytest.mark.req("R-023")
def test_a_booking_left_outside_the_hours_can_still_be_retitled_and_cancelled(api):
    resource = room(api, opens="08:00", closes="18:00")
    early = full(ok(book(api, resource, at(8), at(9)), 201))
    ok(change(api, resource, opens="10:00", closes="16:00"))
    assert ok(move(api, early, title="Still here"))["title"] == "Still here"
    refused(move(api, early, end=at(9, 30)), 422, "outside_hours")
    assert ok(move(api, early, start=at(10), end=at(11)))["start"] == at(10)
    assert ok(api.post(f"/bookings/{early['id']}/cancel", user="ana"))["status"] == "cancelled"


@pytest.mark.req("R-038")
def test_availability_leaves_out_closed_time(api):
    resource = room(api, opens="08:00", closes="18:00")
    assert api.free(resource, at(0), at(0, day=1)) == spans((at(8), at(18)))
    assert api.free(resource, at(6), at(12)) == spans((at(8), at(12)))
    assert api.free(resource, at(12), at(22)) == spans((at(12), at(18)))
    assert api.free(resource, at(19), at(23)) == []
    assert api.free(resource, at(9, 0, 30), at(9, 0, 45)) == spans((at(9, 0, 30), at(9, 0, 45)))


@pytest.mark.req("R-038")
def test_availability_gives_one_interval_for_each_open_day(api):
    resource = room(api, opens="08:00", closes="18:00")
    assert api.free(resource, at(12), at(12, day=3)) == spans(
        (at(12), at(18)), (at(8, day=1), at(18, day=1)), (at(8, day=2), at(18, day=2)), (at(8, day=3), at(12, day=3)))


@pytest.mark.req("R-038")
def test_availability_leaves_out_closed_time_and_bookings_together(api):
    resource = room(api, opens="08:00", closes="18:00")
    ok(book(api, resource, at(8), at(9)), 201)
    ok(book(api, resource, at(12), at(13)), 201)
    ok(book(api, resource, at(17), at(18, day=0)), 201)
    cancelled = ok(book(api, resource, at(14), at(15)), 201)
    ok(api.post(f"/bookings/{cancelled['id']}/cancel", user="ana"))
    assert api.free(resource, at(0), at(0, day=1)) == spans((at(9), at(12)), (at(13), at(17)))


@pytest.mark.req("R-014", "R-038")
def test_availability_still_gives_the_fewest_intervals(api):
    whole = room(api, opens="00:00", closes="24:00")
    assert api.free(whole, at(6), at(6, day=3)) == spans((at(6), at(6, day=3)))
    late = room(api, opens="12:00", closes="24:00")
    assert api.free(late, at(0), at(0, day=2)) == spans((at(12), at(0, day=1)), (at(12, day=1), at(0, day=2)))
    early = room(api, opens="00:00", closes="12:00")
    assert api.free(early, at(6), at(18, day=1)) == spans((at(6), at(12)), (at(0, day=1), at(12, day=1)))


@pytest.mark.req("R-023", "R-038")
def test_availability_follows_a_change_of_hours(api):
    resource = room(api)
    ok(book(api, resource, at(8), at(9)), 201)
    assert api.free(resource, at(6), at(20)) == spans((at(6), at(8)), (at(9), at(20)))
    ok(change(api, resource, opens="10:00", closes="16:00"))
    assert api.free(resource, at(6), at(20)) == spans((at(10), at(16)))
    ok(change(api, resource, opens=None, closes=None))
    assert api.free(resource, at(6), at(20)) == spans((at(6), at(8)), (at(9), at(20)))
