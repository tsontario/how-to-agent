"""R-024 to R-026: the daily limit."""

import pytest

from helpers import at, ok, refused, unique
from medium import book, change, full, listed, move, room, see, someone, together


@pytest.mark.req("R-024")
def test_a_resource_has_no_limit_unless_one_is_given(api):
    assert room(api)["daily_limit"] == 0
    limited = room(api, daily_limit=3)
    assert limited["daily_limit"] == 3
    assert see(api, limited)["daily_limit"] == 3
    assert room(api, daily_limit=50)["daily_limit"] == 50
    assert ok(change(api, limited, daily_limit=0))["daily_limit"] == 0
    assert see(api, limited)["daily_limit"] == 0


@pytest.mark.req("R-024")
@pytest.mark.parametrize("value", [-1, 51, 2.5, 1000], ids=["negative", "above 50", "a fraction", "far too many"])
def test_a_limit_outside_the_range_is_refused(api, value):
    name = unique("Limit")
    refused(api.post("/resources", json={"name": name, "daily_limit": value}), 422, "invalid_limit")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]
    resource = room(api, daily_limit=2)
    refused(change(api, resource, daily_limit=value), 422, "invalid_limit")
    assert see(api, resource)["daily_limit"] == 2


@pytest.mark.req("R-016", "R-024")
@pytest.mark.parametrize("value", ["3", [3], None, True], ids=["a string", "a list", "null", "a boolean"])
def test_a_limit_that_is_not_a_number_is_refused(api, value):
    refused(api.post("/resources", json={"name": unique("Limit"), "daily_limit": value}), 400, "invalid_request")
    refused(change(api, room(api), daily_limit=value), 400, "invalid_request")


@pytest.mark.req("R-025")
def test_a_user_cannot_go_over_the_limit_on_one_day(api):
    resource = room(api, daily_limit=2)
    first = full(ok(book(api, resource, at(9), at(10)), 201))
    second = full(ok(book(api, resource, at(11), at(12)), 201))
    refused(book(api, resource, at(13), at(14)), 409, "limit_reached")
    refused(book(api, resource, at(23), at(1, day=1)), 409, "limit_reached")
    assert listed(api, resource) == [first, second]


@pytest.mark.req("R-025")
def test_the_limit_is_counted_for_each_user_day_and_resource(api):
    resource, other = room(api, daily_limit=1), room(api, daily_limit=1)
    ok(book(api, resource, at(9), at(10)), 201)
    assert book(api, resource, at(11), at(12), user="ben").status_code == 201
    assert book(api, resource, at(9, day=1), at(10, day=1)).status_code == 201
    assert book(api, other, at(9), at(10)).status_code == 201
    assert book(api, resource, at(22, day=-1), at(2), user="ana").status_code == 201
    refused(book(api, resource, at(13), at(14)), 409, "limit_reached")
    refused(book(api, resource, at(13), at(14), user="ben"), 409, "limit_reached")


@pytest.mark.req("R-011", "R-025")
def test_a_cancelled_booking_does_not_count_towards_the_limit(api):
    resource = room(api, daily_limit=1)
    first = ok(book(api, resource, at(9), at(10)), 201)
    refused(book(api, resource, at(11), at(12)), 409, "limit_reached")
    ok(api.post(f"/bookings/{first['id']}/cancel", user="ana"))
    assert book(api, resource, at(11), at(12)).status_code == 201
    refused(book(api, resource, at(13), at(14)), 409, "limit_reached")


@pytest.mark.req("R-012", "R-025")
def test_a_booking_cannot_be_moved_onto_a_full_day(api):
    resource = room(api, daily_limit=1)
    today = full(ok(book(api, resource, at(9), at(10)), 201))
    tomorrow = full(ok(book(api, resource, at(9, day=1), at(10, day=1)), 201))
    refused(move(api, tomorrow, start=at(13), end=at(14)), 409, "limit_reached")
    assert listed(api, resource) == [today, tomorrow]
    assert ok(move(api, tomorrow, start=at(13, day=2), end=at(14, day=2)))["start"] == at(13, day=2)


@pytest.mark.req("R-025")
def test_a_booking_can_be_changed_within_its_own_day_at_the_limit(api):
    resource = room(api, daily_limit=2)
    first = ok(book(api, resource, at(9), at(10)), 201)
    ok(book(api, resource, at(11), at(12)), 201)
    assert ok(move(api, first, start=at(14), end=at(15)))["start"] == at(14)
    assert ok(move(api, first, title="Renamed"))["title"] == "Renamed"
    assert ok(move(api, first, end=at(16)))["end"] == at(16)


@pytest.mark.req("R-025")
def test_changing_the_limit_leaves_bookings_as_they_are(api):
    resource = room(api, daily_limit=3)
    held = [full(ok(book(api, resource, at(hour), at(hour + 1)), 201)) for hour in (9, 11, 13)]
    ok(change(api, resource, daily_limit=1))
    assert listed(api, resource) == held
    refused(book(api, resource, at(15), at(16)), 409, "limit_reached")
    assert ok(move(api, held[0], start=at(17), end=at(18)))["start"] == at(17)
    ok(change(api, resource, daily_limit=0))
    assert book(api, resource, at(15), at(16)).status_code == 201


@pytest.mark.req("R-025")
def test_a_limit_of_zero_is_no_limit(api):
    resource = room(api)
    for quarter in range(12):
        assert book(api, resource, at(9, 15 * quarter), at(9, 15 * quarter + 15)).status_code == 201


@pytest.mark.req("R-026")
def test_the_limit_holds_when_requests_arrive_together(api):
    for day in range(4):
        resource, user = room(api, daily_limit=1), someone()
        calls = [lambda hour=hour: book(api, resource, at(hour, day=day), at(hour + 1, day=day), user=user) for hour in range(8, 20)]
        responses = together(calls)
        assert sorted(response.status_code for response in responses) == [201] + [409] * 11
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "limit_reached")
        assert len(listed(api, resource)) == 1


@pytest.mark.req("R-026")
def test_the_limit_holds_for_each_user_when_requests_arrive_together(api):
    resource = room(api, daily_limit=2)
    users = [someone() for _ in range(3)]
    calls = [lambda n=n: book(api, resource, at(8, 15 * n), at(8, 15 * n + 15), user=users[n % 3]) for n in range(18)]
    responses = together(calls)
    assert sorted(response.status_code for response in responses) == [201] * 6 + [409] * 12
    held = listed(api, resource)
    assert sorted(sum(booking["user_id"] == user for booking in held) for user in users) == [2, 2, 2]
