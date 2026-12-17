"""R-016 with the codes this rung adds: when several reasons apply, the one listed first is given."""

import pytest

from helpers import at, ok, refused, unique
from medium import book, change, listed, move, repeat, retire, room, see, settings

pytestmark = pytest.mark.req("R-016")


def test_refusals_of_a_new_booking_keep_the_listed_order(api):
    resource = room(api, daily_limit=1)
    ok(book(api, resource, at(6), at(7), user="ben"), 201)
    ok(book(api, resource, at(12), at(13), user="cho"), 201)
    ok(book(api, resource, at(9), at(10), user="ana"), 201)
    ok(change(api, resource, opens="08:00", closes="18:00"))
    path = f"/resources/{resource['id']}/bookings"

    def ask(**fields):
        return api.post(path, user="ana", json={"title": "Planning", "start": at(12), "end": at(13), **fields})

    refused(ask(title="", start="noon"), 422, "invalid_title")
    refused(ask(start="noon", end=at(3, day=-40)), 422, "invalid_time")
    refused(ask(start=at(3, 5, day=-40), end=at(4, day=-40)), 422, "invalid_interval")
    refused(ask(start=at(3, day=-40), end=at(4, day=-40)), 422, "in_the_past")
    refused(ask(start=at(6), end=at(7)), 422, "outside_hours")
    refused(ask(start=at(12), end=at(13)), 409, "conflict")
    refused(ask(start=at(14), end=at(15)), 409, "limit_reached")
    assert len(listed(api, resource)) == 3


def test_refusals_of_a_new_series_keep_the_listed_order(api):
    resource = room(api)

    def ask(**fields):
        return repeat(api, resource, **fields)

    refused(ask(title="", repeat="yearly", start="noon"), 422, "invalid_title")
    refused(ask(repeat="yearly", start="noon"), 422, "invalid_repeat")
    refused(ask(count=99, start=at(9, 5)), 422, "invalid_repeat")
    refused(ask(count="many", title=""), 400, "invalid_request")
    ok(retire(api, resource))
    refused(ask(count="many", title=""), 400, "invalid_request")
    refused(ask(title="", repeat="yearly"), 409, "resource_retired")
    assert listed(api, resource) == []


def test_a_retired_resource_comes_after_the_shape_of_the_request_and_before_its_values(api):
    resource = room(api)
    ok(retire(api, resource))
    path = f"/resources/{resource['id']}/bookings"
    refused(api.post(path, json={"title": "", "start": "noon", "end": at(10)}), 401, "user_required")
    refused(api.post(path, user="ana", json={"title": "Planning", "start": at(9)}), 400, "invalid_request")
    refused(api.post(path, user="ana", json={"title": "", "start": "noon", "end": at(10)}), 409, "resource_retired")
    refused(book(api, resource, at(9, day=-40), at(10, day=-40)), 409, "resource_retired")


def test_refusals_of_a_change_to_a_booking_keep_the_listed_order(api):
    resource = room(api)
    booking = ok(book(api, resource, at(9), at(10), user="ana"), 201)
    cancelled = ok(book(api, resource, at(11), at(12), user="ana"), 201)
    ok(api.post(f"/bookings/{cancelled['id']}/cancel", user="ana"))
    ok(retire(api, resource))
    refused(move(api, booking, user="ben", start=at(13), end=at(14)), 403, "forbidden")
    refused(move(api, cancelled, start=at(13), end=at(14)), 409, "already_cancelled")
    refused(move(api, booking, start=13), 400, "invalid_request")
    refused(move(api, booking, title="", start="noon"), 409, "resource_retired")
    refused(move(api, booking, title=""), 422, "invalid_title")


def test_refusals_of_a_moved_booking_keep_the_listed_order(api):
    resource = room(api, daily_limit=1)
    ok(book(api, resource, at(6, day=1), at(7, day=1), user="ben"), 201)
    ok(book(api, resource, at(12, day=1), at(13, day=1), user="cho"), 201)
    ok(book(api, resource, at(9, day=1), at(10, day=1), user="ana"), 201)
    mine = ok(book(api, resource, at(9), at(10), user="ana"), 201)
    ok(change(api, resource, opens="08:00", closes="18:00"))
    refused(move(api, mine, start=at(3, day=-40), end=at(4, day=-40)), 422, "in_the_past")
    refused(move(api, mine, start=at(6, day=1), end=at(7, day=1)), 422, "outside_hours")
    refused(move(api, mine, start=at(12, day=1), end=at(13, day=1)), 409, "conflict")
    refused(move(api, mine, start=at(14, day=1), end=at(15, day=1)), 409, "limit_reached")
    assert ok(api.get(f"/bookings/{mine['id']}"))["start"] == at(9)


def test_refusals_of_a_new_resource_keep_the_listed_order(api):
    taken = room(api)["name"]

    def ask(**fields):
        return api.post("/resources", json={"name": taken, **fields})

    refused(ask(name=" ", opens=8), 400, "invalid_request")
    refused(ask(name=" ", opens="18:00", closes="08:00", daily_limit=99), 422, "invalid_name")
    refused(ask(opens="18:00", closes="08:00", daily_limit=99), 422, "invalid_hours")
    refused(ask(opens="08:00", closes="18:00", daily_limit=99), 422, "invalid_limit")
    refused(ask(opens="08:00", closes="18:00", daily_limit=9), 409, "name_taken")


def test_refusals_of_a_change_to_a_resource_keep_the_listed_order(api):
    resource = room(api)
    refused(api.patch("/resources/no-such-resource", json={}), 404, "not_found")
    refused(change(api, resource, opens="18:00", closes="08:00", daily_limit=99), 422, "invalid_hours")
    refused(change(api, resource, daily_limit=99, opens="08:00", closes="18:00"), 422, "invalid_limit")
    retired = ok(retire(api, resource))
    refused(change(api, resource), 400, "invalid_request")
    refused(change(api, resource, daily_limit="many"), 400, "invalid_request")
    refused(change(api, resource, opens="18:00", closes="08:00", daily_limit=99), 409, "resource_retired")
    assert settings(see(api, resource)) == settings(retired)


def test_unknown_things_are_not_found_whatever_else_is_wrong(api):
    refused(api.post("/resources/no-such-resource/retire"), 404, "not_found")
    refused(api.get("/resources/no-such-resource/next-free"), 404, "not_found")
    refused(api.get("/resources/no-such-resource/usage", params={"from": "x"}), 404, "not_found")
    refused(api.post("/resources/no-such-resource/series", user="ana", json=[unique("x")]), 404, "not_found")
    refused(api.post("/series/no-such-series/cancel", user="ana"), 404, "not_found")
