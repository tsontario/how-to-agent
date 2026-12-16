"""R-081 to R-083: the version of a Booking."""

import pytest

from helpers import at, ok, refused
from large import alter, call_off, cancel_many, entry, family, fetch, hand, label, queue, relocate, reserve, reserve_in, version_of, whole
from medium import history, repeat, room, someone, together


@pytest.mark.req("R-081")
def test_a_booking_starts_at_version_1_and_gains_one_with_every_history_entry(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here, at(9), at(10)), 201)
    assert booking["version"] == 1
    assert ok(alter(api, booking, title="Second"))["version"] == 2
    assert ok(alter(api, booking, title="Second"))["version"] == 2
    assert ok(alter(api, booking, start=at(11), end=at(12), notes="later"))["version"] == 3
    assert ok(relocate(api, booking, there))["version"] == 4
    assert ok(relocate(api, booking, there))["version"] == 4
    assert ok(hand(api, booking, "ben"))["version"] == 5
    assert ok(hand(api, booking, "ben", user="ben"))["version"] == 5
    refused(alter(api, booking, user="ben", title=""), 422, "invalid_title")
    assert version_of(api, booking) == 5
    assert ok(call_off(api, booking, user="ben"))["version"] == 6
    assert version_of(api, booking) == 6 == len(history(api, booking))


@pytest.mark.req("R-081")
def test_every_booking_the_service_returns_has_its_version(api):
    resource, user, group = room(api), someone(), label("pool")
    booking = ok(reserve(api, resource, at(9), at(10), user=user), 201)
    ok(alter(api, booking, user=user, title="Changed"))
    window = {"from": at(0), "to": at(0, day=1)}
    assert [found["version"] for found in ok(api.get(f"/resources/{resource['id']}/bookings", params=window))] == [2]
    assert [found["version"] for found in ok(api.get(f"/users/{user}/bookings", params=window))] == [2]
    series = ok(repeat(api, resource, user=user, start=at(13), end=at(14), count=2), 201)
    assert [found["version"] for found in series["bookings"]] == [1, 1]
    ok(alter(api, series["bookings"][1], user=user, title="Changed"))
    assert [found["version"] for found in ok(api.get(f"/series/{series['id']}"))["bookings"]] == [1, 2]
    pooled, = family(api, 1, group=group)
    assert ok(reserve_in(api, group, user=user), 201)["version"] == 1
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    assert sorted(found["version"] for found in ok(cancel_many(api, user))) == [2, 2, 3, 3]
    assert version_of(api, {"id": entry(api, wanted)["booking_id"]}) == 1


@pytest.mark.req("R-082")
def test_a_request_that_carries_the_current_version_goes_through(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here), 201)
    assert ok(alter(api, booking, version=1, title="Second"))["version"] == 2
    assert ok(relocate(api, booking, there, version=2))["version"] == 3
    assert ok(hand(api, booking, "ben", version=3))["version"] == 4
    assert ok(alter(api, booking, user="ben", version=4, title="Second"))["version"] == 4
    assert ok(call_off(api, booking, user="ben", version=4))["version"] == 5


@pytest.mark.req("R-082")
def test_a_request_that_carries_another_version_is_stale(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here), 201)
    current = whole(ok(alter(api, booking, title="Second")))
    refused(alter(api, booking, version=1, title="Third"), 409, "stale")
    refused(alter(api, booking, version=3, title="Third"), 409, "stale")
    refused(call_off(api, booking, version=1), 409, "stale")
    refused(relocate(api, booking, there, version=1), 409, "stale")
    refused(hand(api, booking, "ben", version=1), 409, "stale")
    refused(alter(api, booking, version=1, title="Second"), 409, "stale")
    assert fetch(api, booking) == current and version_of(api, booking) == 2
    assert len(history(api, booking)) == 2
    assert ok(alter(api, booking, title="Third"))["version"] == 3


@pytest.mark.req("R-016", "R-082")
@pytest.mark.parametrize("header", ["one", "1.0", "-1", '"1"', "1 2"], ids=["a word", "a fraction", "negative", "in quotes", "two numbers"])
def test_a_version_must_be_a_whole_number_in_digits(api, header):
    here, there = room(api), room(api)
    booking = whole(ok(reserve(api, here), 201))
    headers = {"If-Match": header}
    refused(api.patch(f"/bookings/{booking['id']}", user="ana", json={"title": "Second"}, headers=headers), 400, "invalid_request")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ana", headers=headers), 400, "invalid_request")
    refused(api.post(f"/bookings/{booking['id']}/move", user="ana", json={"resource_id": there["id"]}, headers=headers), 400, "invalid_request")
    refused(api.post(f"/bookings/{booking['id']}/transfer", user="ana", json={"user_id": "ben"}, headers=headers), 400, "invalid_request")
    assert fetch(api, booking) == booking


@pytest.mark.req("R-016", "R-082")
def test_a_stale_version_has_its_place_among_the_reasons_for_refusal(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here), 201)
    refused(api.patch(f"/bookings/{booking['id']}", json={"title": "x"}, headers={"If-Match": "9"}), 401, "user_required")
    refused(api.patch("/bookings/no-such-booking", user="ana", json={"title": "x"}, headers={"If-Match": "9"}), 404, "not_found")
    refused(alter(api, booking, version=9), 400, "invalid_request")
    refused(alter(api, booking, user="ben", version=9, title="x"), 403, "forbidden")
    refused(alter(api, booking, version=9, title=""), 409, "stale")
    refused(relocate(api, booking, {"id": "no-such-resource"}, version=9), 409, "stale")
    refused(hand(api, booking, "", version=9), 409, "stale")
    ok(call_off(api, booking))
    refused(call_off(api, booking, version=1), 409, "stale")
    refused(call_off(api, booking, version=2), 409, "already_cancelled")
    refused(alter(api, booking, version=1, title="x"), 409, "stale")
    refused(relocate(api, booking, there, version=2), 409, "already_cancelled")


@pytest.mark.req("R-016", "R-082")
def test_a_version_counts_only_where_the_interface_shows_it(api):
    resource, user = room(api), someone()
    series = ok(repeat(api, resource, user=user, count=2), 201)
    stale = {"If-Match": "99"}
    assert ok(api.get(f"/bookings/{series['bookings'][0]['id']}", headers={"If-Match": "not a version"}))["version"] == 1
    cancelled = ok(api.post(f"/series/{series['id']}/cancel", user=user, headers=stale))
    assert [found["status"] for found in cancelled["bookings"]] == ["cancelled"] * 2
    ok(reserve(api, resource, at(13), at(14), user=user), 201)
    body = {"from": at(0), "to": at(0, day=1)}
    assert len(ok(api.post(f"/users/{user}/bookings/cancel", user=user, json=body, headers=stale))) == 1
    assert ok(api.post(f"/resources/{resource['id']}/bookings", user=user, headers=stale,
                       json={"title": "Planning", "start": at(15), "end": at(16)}), 201)["version"] == 1


@pytest.mark.req("R-083")
def test_only_one_of_several_changes_that_carry_the_same_version_succeeds(api):
    for _ in range(3):
        booking = ok(reserve(api, room(api)), 201)
        responses = together([lambda n=n: alter(api, booking, version=1, title=f"Title {n}") for n in range(6)])
        assert sorted(response.status_code for response in responses) == [200] + [409] * 5
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "stale")
        assert version_of(api, booking) == 2 == len(history(api, booking))


@pytest.mark.req("R-083")
def test_only_one_of_several_kinds_of_request_that_carry_the_same_version_succeeds(api):
    for _ in range(4):
        here, there = room(api), room(api)
        booking = ok(reserve(api, here), 201)
        responses = together([
            lambda: alter(api, booking, version=1, notes="changed"), lambda: alter(api, booking, version=1, start=at(11), end=at(12)),
            lambda: relocate(api, booking, there, version=1), lambda: hand(api, booking, "ben", version=1),
            lambda: call_off(api, booking, version=1)])
        assert sum(response.status_code == 200 for response in responses) == 1
        handed_over = fetch(api, booking)["user_id"] == "ben"
        for response in responses:
            if response.status_code != 200:
                refused(response, 403, "forbidden") if handed_over else refused(response, 409, "stale")
        assert version_of(api, booking) == 2 == len(history(api, booking))
