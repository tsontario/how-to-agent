"""R-093: cancelling many Bookings at once."""

import pytest

from helpers import at, ok, refused
from large import cancel_many, fetch, held, reserve, whole
from medium import history, of_user, repeat, room, someone

pytestmark = pytest.mark.req("R-093")


def test_a_user_can_cancel_all_of_their_bookings_in_a_window(api):
    here, there, user = room(api), room(api), someone()
    before = whole(ok(reserve(api, here, at(8), at(9, 30), user=user), 201))
    first = whole(ok(reserve(api, there, at(11), at(12), user=user), 201))
    second = whole(ok(reserve(api, here, at(9, 30), at(10), user=user), 201))
    at_the_end = whole(ok(reserve(api, here, at(15), at(16), user=user), 201))
    next_day = whole(ok(reserve(api, here, at(9, day=1), at(10, day=1), user=user), 201))
    other = whole(ok(reserve(api, here, at(12), at(13), user="ben"), 201))
    done = ok(cancel_many(api, user, at(9), at(15)))
    assert [whole(booking) for booking in done] == [{**second, "status": "cancelled"}, {**first, "status": "cancelled"}]
    assert fetch(api, first)["status"] == "cancelled" and fetch(api, second)["status"] == "cancelled"
    assert [booking["id"] for booking in of_user(api, user)] == [before["id"], at_the_end["id"], next_day["id"]]
    assert held(api, here) == [before, other, at_the_end, next_day]
    last = history(api, first)[-1]
    assert (last["action"], last["by"], last["changes"]) == ("cancelled", user, {})
    assert ok(cancel_many(api, user, at(9), at(15))) == []
    assert len(ok(cancel_many(api, user, at(0), at(0, day=2)))) == 3
    assert held(api, here) == [other]


def test_cancelling_many_takes_the_bookings_of_a_series_one_by_one(api):
    resource, user = room(api), someone()
    series = ok(repeat(api, resource, user=user, count=4), 201)
    done = ok(cancel_many(api, user, at(0, day=1), at(0, day=3)))
    assert [booking["id"] for booking in done] == [series["bookings"][1]["id"], series["bookings"][2]["id"]]
    after = ok(api.get(f"/series/{series['id']}"))
    assert [booking["status"] for booking in after["bookings"]] == ["active", "cancelled", "cancelled", "active"]
    assert [entry["action"] for entry in history(api, series["bookings"][1])] == ["created", "cancelled"]


def test_cancelling_many_is_only_for_the_users_own_bookings(api):
    resource, user = room(api), someone()
    booking = whole(ok(reserve(api, resource, at(9), at(10), user=user), 201))
    path = f"/users/{user}/bookings/cancel"
    window = {"from": at(0), "to": at(0, day=1)}
    refused(api.post(path, json=window), 401, "user_required")
    refused(api.post(path, user="ben", json=window), 403, "forbidden")
    refused(api.post(path, user="ben", json={"from": "noon", "to": at(1)}), 403, "forbidden")
    refused(api.post(path, user="ben", json={"from": at(0)}), 400, "invalid_request")
    assert held(api, resource) == [booking]
    assert ok(api.post(path, user=user, json=window))[0]["id"] == booking["id"]


@pytest.mark.req("R-016")
def test_a_bad_window_for_cancelling_many_is_refused(api):
    resource, user = room(api), someone()
    booking = whole(ok(reserve(api, resource, at(9), at(10), user=user), 201))
    path = f"/users/{user}/bookings/cancel"
    refused(api.post(path, user=user, json=[at(0), at(1)]), 400, "invalid_request")
    refused(api.post(path, user=user, json={"from": at(0)}), 400, "invalid_request")
    refused(api.post(path, user=user, json={"from": 9, "to": at(1)}), 400, "invalid_request")
    refused(api.post(path, user=user, json={"from": "noon", "to": at(1)}), 422, "invalid_time")
    refused(api.post(path, user=user, json={"from": at(1), "to": at(1)}), 422, "invalid_interval")
    refused(api.post(path, user=user, json={"from": at(12), "to": at(8)}), 422, "invalid_interval")
    assert held(api, resource) == [booking]
    assert len(ok(api.post(path, user=user, json={"from": at(9, 0, 0), "to": at(9, 0, 1)}))) == 1
