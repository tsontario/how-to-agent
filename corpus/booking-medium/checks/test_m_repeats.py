"""R-036 and R-037: a request repeated with the same idempotency key creates nothing more."""

import pytest

from helpers import at, ok, refused, unique
from medium import actions, book, full, listed, move, repeat, room, series_view, together


@pytest.mark.req("R-036")
def test_a_repeated_request_gives_back_what_the_first_one_created(api):
    resource, key = room(api), unique("key")
    first = ok(book(api, resource, at(9), at(10), key=key), 201)
    again = ok(book(api, resource, at(9), at(10), key=key), 200)
    assert full(again) == full(first)
    assert listed(api, resource) == [full(first)]
    assert actions(api, first) == ["created"]
    assert full(ok(book(api, resource, at(9), at(10), key=key), 200)) == full(first)


@pytest.mark.req("R-036")
def test_the_rest_of_a_repeated_request_is_not_looked_at(api):
    resource, key = room(api), unique("key")
    first = full(ok(book(api, resource, at(9), at(10), key=key), 201))
    path = f"/resources/{resource['id']}/bookings"
    headers = {"Idempotency-Key": key}
    assert full(ok(book(api, resource, at(14), at(15), title="Another", key=key), 200)) == first
    assert full(ok(api.post(path, user="ana", headers=headers, json={"title": ""}), 200)) == first
    assert full(ok(api.post(path, user="ana", headers=headers, json=["not", "an", "object"]), 200)) == first
    assert full(ok(api.post(path, user="ana", headers=headers, data="not json"), 200)) == first
    assert listed(api, resource) == [first]


@pytest.mark.req("R-036")
def test_a_repeated_request_shows_the_booking_as_it_is_now(api):
    resource, key = room(api), unique("key")
    first = ok(book(api, resource, at(9), at(10), key=key), 201)
    changed = full(ok(move(api, first, title="Renamed", start=at(11), end=at(12))))
    assert full(ok(book(api, resource, at(9), at(10), key=key), 200)) == changed
    cancelled = full(ok(api.post(f"/bookings/{first['id']}/cancel", user="ana")))
    assert full(ok(book(api, resource, at(9), at(10), key=key), 200)) == cancelled
    assert listed(api, resource) == []


@pytest.mark.req("R-036")
def test_a_key_counts_only_for_the_same_user_and_path(api):
    resource, other, key = room(api), room(api), unique("key")
    first = ok(book(api, resource, at(9), at(10), user="ana", key=key), 201)
    second = ok(book(api, resource, at(11), at(12), user="ben", key=key), 201)
    third = ok(book(api, other, at(9), at(10), user="ana", key=key), 201)
    series = ok(repeat(api, resource, user="ana", start=at(13), end=at(14), key=key), 201)
    assert len({first["id"], second["id"], third["id"], series["bookings"][0]["id"]}) == 4
    refused(book(api, resource, at(9), at(10), user="cho", key=key), 409, "conflict")
    assert ok(book(api, resource, at(9), at(10), user="ben", key=key), 200)["id"] == second["id"]
    assert ok(book(api, resource, at(11), at(12), user="ana", key=key), 200)["id"] == first["id"]


@pytest.mark.req("R-036")
def test_a_refused_request_does_not_use_up_its_key(api):
    resource, key = room(api), unique("key")
    ok(book(api, resource, at(9), at(10), user="ben"), 201)
    refused(book(api, resource, at(9), at(10), key=key), 409, "conflict")
    refused(book(api, resource, at(9), at(10), title="", key=key), 422, "invalid_title")
    created = ok(book(api, resource, at(11), at(12), key=key), 201)
    assert ok(book(api, resource, at(9), at(10), key=key), 200)["id"] == created["id"]
    assert len(listed(api, resource)) == 2


@pytest.mark.req("R-036")
def test_requests_without_a_key_are_never_taken_as_repeats(api):
    resource = room(api)
    ok(book(api, resource, at(9), at(10)), 201)
    refused(book(api, resource, at(9), at(10)), 409, "conflict")
    refused(book(api, resource, at(9), at(10), key=""), 409, "conflict")
    assert book(api, resource, at(11), at(12), key="").status_code == 201
    assert book(api, resource, at(13), at(14), key="").status_code == 201


@pytest.mark.req("R-016", "R-036")
def test_the_order_of_refusals_around_a_key(api):
    resource, key = room(api), unique("key")
    ok(book(api, resource, at(9), at(10), key=key), 201)
    refused(book(api, resource, at(9), at(10), user=None, key=key), 401, "user_required")
    refused(book(api, {"id": "no-such-resource"}, at(9), at(10), key=key), 404, "not_found")
    refused(book(api, resource, at(11), at(12), key="k" * 101), 400, "invalid_request")
    assert book(api, resource, at(11), at(12), key="k" * 100 + unique("")[:0]).status_code in (200, 201)
    assert len(listed(api, resource)) == 2


@pytest.mark.req("R-036")
def test_a_repeated_series_request_gives_back_the_series(api):
    resource, key = room(api), unique("key")
    series = series_view(ok(repeat(api, resource, count=3, key=key), 201))
    assert series_view(ok(repeat(api, resource, count=3, key=key), 200)) == series
    assert series_view(ok(repeat(api, resource, count=30, repeat="hourly", key=key), 200)) == series
    assert listed(api, resource) == series["bookings"]
    cancelled = series_view(ok(api.post(f"/series/{series['id']}/cancel", user="ana")))
    assert series_view(ok(repeat(api, resource, count=3, key=key), 200)) == cancelled
    assert listed(api, resource) == []


@pytest.mark.req("R-037")
def test_identical_requests_made_together_create_one_booking(api):
    for day in range(4):
        resource, key = room(api), unique("key")
        responses = together([lambda: book(api, resource, at(9, day=day), at(10, day=day), key=key)] * 10)
        assert sorted(response.status_code for response in responses) == [200] * 9 + [201]
        assert len({response.json()["id"] for response in responses}) == 1
        assert listed(api, resource) == [full(responses[0].json())]


@pytest.mark.req("R-037")
def test_identical_series_requests_made_together_create_one_series(api):
    resource, key = room(api), unique("key")
    responses = together([lambda: repeat(api, resource, count=4, key=key)] * 8)
    assert sorted(response.status_code for response in responses) == [200] * 7 + [201]
    assert len({response.json()["id"] for response in responses}) == 1
    assert listed(api, resource) == series_view(responses[0].json())["bookings"]


@pytest.mark.req("R-025", "R-037")
def test_a_repeat_made_together_is_not_refused_for_the_limit(api):
    resource, key = room(api, daily_limit=1), unique("key")
    responses = together([lambda: book(api, resource, at(9), at(10), key=key)] * 8)
    assert sorted(response.status_code for response in responses) == [200] * 7 + [201]
    refused(book(api, resource, at(11), at(12)), 409, "limit_reached")
