"""R-016 with the codes this rung adds: when several reasons apply, the one listed first is given."""

import pytest

from helpers import at, ok, refused, unique
from large import (alter, call_off, close, closures, date, extend, extras, fetch, from_now, hand, held, on, queue, relocate, reserve, rules,
                   waiting, whole)
from medium import change, repeat, retire, room, see

pytestmark = pytest.mark.req("R-016")
LONG = "n" * 1001


def test_refusals_of_a_new_booking_keep_the_listed_order(api):
    resource = room(api, daily_limit=1, capacity=4)
    for start, end, user in ((at(9), at(10), "ana"), (at(12), at(13), "ben"), (at(6), at(6, 15), "cho"), (at(15), at(16), "dan")):
        ok(reserve(api, resource, start, end, user=user), 201)
    ok(close(api, resource, at(16), at(17)), 201)
    ok(change(api, resource, opens="08:00", closes="18:00", min_minutes=30, max_minutes=120))

    def ask(start=at(12), end=at(13), **fields):
        return reserve(api, resource, start, end, user="ana", **fields)

    refused(ask(title="", party_size=0, notes=LONG, start="noon"), 422, "invalid_title")
    refused(ask(party_size=0, notes=LONG, start="noon"), 422, "invalid_party")
    refused(ask(notes=LONG, start="noon"), 422, "invalid_notes")
    refused(ask(start="noon", end=at(3, 5, day=-40), party_size=9), 422, "invalid_time")
    refused(ask(start=at(3, 5, day=-40), end=at(3, 15, day=-40), party_size=9), 422, "invalid_interval")
    refused(ask(start=at(3, day=-40), end=at(3, 15, day=-40), party_size=9), 422, "in_the_past")
    refused(ask(start=at(6), end=at(6, 15), party_size=9), 422, "too_short")
    refused(ask(start=at(5), end=at(7, 15), party_size=9), 422, "too_long")
    refused(ask(start=at(6), end=at(7), party_size=9), 422, "outside_hours")
    refused(ask(start=at(15, 30), end=at(16, 30), party_size=9), 422, "closed")
    refused(ask(party_size=9), 422, "over_capacity")
    refused(ask(), 409, "conflict")
    refused(ask(start=at(13), end=at(14)), 409, "limit_reached")
    assert len(held(api, resource)) == 4


def test_notice_and_distance_come_after_the_past_and_before_the_length(api):
    soon = from_now()
    near = room(api, min_notice_minutes=120, min_minutes=30)
    refused(reserve(api, near, at(3, day=-40), at(3, 15, day=-40)), 422, "in_the_past")
    refused(reserve(api, near, soon(60), soon(75)), 422, "too_soon")
    refused(reserve(api, near, soon(150), soon(165)), 422, "too_short")
    far = room(api, max_days_ahead=7, min_minutes=30, opens="12:00", closes="13:00")
    refused(reserve(api, far, at(9), at(9, 15)), 422, "too_far_ahead")
    assert held(api, near, soon(0), at(0, day=40)) == [] and held(api, far, soon(0), at(0, day=40)) == []


def test_refusals_of_a_change_to_a_booking_keep_the_listed_order(api):
    resource = room(api, capacity=4)
    booking = whole(ok(reserve(api, resource, at(9), at(10), user="ana"), 201))
    ok(reserve(api, resource, at(12), at(13), user="ben"), 201)
    ok(close(api, resource, at(16), at(17)), 201)
    ok(change(api, resource, opens="08:00", closes="18:00", min_minutes=30, max_minutes=120))
    refused(alter(api, booking, title="", party_size=0, notes=LONG, start="noon"), 422, "invalid_title")
    refused(alter(api, booking, party_size=0, notes=LONG, start="noon"), 422, "invalid_party")
    refused(alter(api, booking, notes=LONG, start="noon"), 422, "invalid_notes")
    refused(alter(api, booking, start="noon", party_size=9), 422, "invalid_time")
    refused(alter(api, booking, start=at(9, 5), party_size=9), 422, "invalid_interval")
    refused(alter(api, booking, start=at(6), end=at(6, 15), party_size=9), 422, "too_short")
    refused(alter(api, booking, start=at(6), end=at(7), party_size=9), 422, "outside_hours")
    refused(alter(api, booking, start=at(16), end=at(17), party_size=9), 422, "closed")
    refused(alter(api, booking, start=at(12), end=at(13), party_size=9), 422, "over_capacity")
    refused(alter(api, booking, start=at(12), end=at(13)), 409, "conflict")
    assert fetch(api, booking) == booking
    ok(retire(api, resource))
    refused(alter(api, booking, title="", start="noon"), 409, "resource_retired")
    refused(alter(api, booking, title="", party_size=0, notes=LONG), 422, "invalid_title")
    refused(alter(api, booking, party_size=0, notes=LONG), 422, "invalid_party")
    assert fetch(api, booking) == booking


def test_refusals_of_a_new_resource_keep_the_listed_order(api):
    taken = room(api)["name"]

    def ask(**fields):
        return api.post("/resources", json={"name": taken, **fields})

    refused(ask(name=" ", capacity="large"), 400, "invalid_request")
    refused(ask(name=" ", opens="18:00", closes="08:00", daily_limit=99, capacity=-1), 422, "invalid_name")
    refused(ask(opens="18:00", closes="08:00", daily_limit=99, capacity=-1), 422, "invalid_hours")
    refused(ask(daily_limit=99, capacity=-1, features=["A"]), 422, "invalid_limit")
    refused(ask(capacity=-1), 422, "invalid_setting")
    refused(ask(min_minutes=60, max_minutes=30), 422, "invalid_setting")
    refused(ask(capacity=10), 409, "name_taken")


def test_refusals_of_a_change_to_a_resource_keep_the_listed_order(api):
    resource = room(api)
    refused(api.patch("/resources/no-such-resource", json={"capacity": "large"}), 404, "not_found")
    refused(change(api, resource, capacity="large", daily_limit=99), 400, "invalid_request")
    refused(change(api, resource, name="Renamed"), 400, "invalid_request")
    refused(change(api, resource, opens="18:00", closes="08:00", daily_limit=99, group="Floor"), 422, "invalid_hours")
    refused(change(api, resource, daily_limit=99, group="Floor"), 422, "invalid_limit")
    refused(change(api, resource, group="Floor", weekly_limit=1), 422, "invalid_setting")
    assert rules(see(api, resource)) == rules(resource) and extras(see(api, resource)) == extras(resource)
    ok(retire(api, resource))
    refused(change(api, resource, features="tv"), 400, "invalid_request")
    refused(change(api, resource, opens="18:00", closes="08:00", capacity=-1), 409, "resource_retired")
    refused(change(api, resource, capacity=10), 409, "resource_retired")


def test_refusals_of_a_new_series_keep_the_listed_order(api):
    resource = room(api, min_minutes=30, max_minutes=120, weekly_limit=1)
    ok(close(api, resource, on(1, 8), on(1, 12)), 201)

    def ask(start=on(0, 9), end=on(0, 10), **fields):
        return repeat(api, resource, start=start, end=end, **fields)

    refused(ask(title="", count=99, start="noon"), 422, "invalid_title")
    refused(ask(count=99, start="noon"), 422, "invalid_repeat")
    refused(ask(start="noon"), 422, "invalid_time")
    refused(ask(end=on(0, 9, 15), count=2), 422, "too_short")
    refused(ask(count=2), 422, "closed")
    refused(ask(start=on(2, 9), end=on(2, 10), count=2), 409, "limit_reached")
    assert held(api, resource) == []


def test_refusals_of_a_closure_keep_the_listed_order(api):
    resource = room(api)
    ok(reserve(api, resource, at(9), at(10)), 201)
    refused(close(api, resource, title="", start="noon"), 422, "invalid_title")
    refused(close(api, resource, start="noon", end=at(9, 5)), 422, "invalid_time")
    refused(close(api, resource, at(9, 5), at(10)), 422, "invalid_interval")
    refused(close(api, resource, at(9), at(10)), 409, "conflict")
    ok(retire(api, resource))
    refused(close(api, resource, title="", start="noon"), 409, "resource_retired")
    assert closures(api, resource) == []


def test_refusals_of_a_move_keep_the_listed_order(api):
    here, there, gone = room(api), room(api, capacity=2, opens="12:00", closes="18:00"), room(api)
    ok(retire(api, gone))
    booking = whole(ok(reserve(api, here, at(9), at(10), party_size=3), 201))
    cancelled = ok(call_off(api, ok(reserve(api, here, at(11), at(12)), 201)))
    refused(relocate(api, booking, {"id": "no-such-resource"}, user="ben"), 403, "forbidden")
    refused(relocate(api, cancelled, {"id": "no-such-resource"}), 409, "already_cancelled")
    refused(relocate(api, booking, {"id": "no-such-resource"}), 422, "unknown_resource")
    refused(relocate(api, booking, gone), 409, "resource_retired")
    refused(relocate(api, booking, there), 422, "outside_hours")
    ok(change(api, there, opens=None, closes=None))
    refused(relocate(api, booking, there), 422, "over_capacity")
    ok(retire(api, here))
    refused(relocate(api, booking, {"id": "no-such-resource"}), 422, "unknown_resource")
    refused(relocate(api, booking, there), 409, "resource_retired")
    assert fetch(api, booking) == booking


def test_refusals_of_a_hand_over_keep_the_listed_order(api):
    resource = room(api, daily_limit=1)
    booking = whole(ok(reserve(api, resource, at(9), at(10)), 201))
    ok(reserve(api, resource, at(12), at(13), user="ben"), 201)
    cancelled = ok(call_off(api, ok(reserve(api, resource, at(9, day=1), at(10, day=1)), 201)))
    refused(hand(api, booking, "", user="cho"), 403, "forbidden")
    refused(hand(api, cancelled, ""), 409, "already_cancelled")
    refused(hand(api, booking, " "), 422, "invalid_user")
    refused(hand(api, booking, "ben"), 409, "limit_reached")
    assert fetch(api, booking) == booking


def test_refusals_of_an_extension_keep_the_listed_order(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=2), 201)
    ok(reserve(api, resource, at(9, day=2), at(10, day=2), user="ben"), 201)
    refused(extend(api, series, 0, user="ben"), 403, "forbidden")
    refused(extend(api, series, 0), 422, "invalid_repeat")
    refused(extend(api, series, 1), 409, "conflict")
    ok(retire(api, resource))
    refused(api.post(f"/series/{series['id']}/extend", user="ana", json={"count": "one"}), 400, "invalid_request")
    refused(extend(api, series, 0), 409, "resource_retired")


def test_refusals_of_joining_a_waiting_list_keep_the_listed_order(api):
    resource = room(api, daily_limit=1)
    ok(reserve(api, resource, at(9), at(10), user="ben"), 201)
    ok(reserve(api, resource, at(12), at(13), user="zoe"), 201)
    refused(queue(api, resource, at(14), at(15), title=""), 422, "invalid_title")
    refused(queue(api, resource, at(14), at(15)), 409, "not_needed")
    assert waiting(api, resource) == []


def test_unknown_things_of_this_rung_are_not_found_whatever_else_is_wrong(api):
    refused(api.post("/resources/no-such-resource/closures", json=[]), 404, "not_found")
    refused(api.get("/resources/no-such-resource/closures"), 404, "not_found")
    refused(api.call("DELETE", "/closures/no-such-closure"), 404, "not_found")
    refused(api.post("/resources/no-such-resource/waiting", user="zoe", json=[]), 404, "not_found")
    refused(api.get("/resources/no-such-resource/bookings.csv"), 404, "not_found")
    refused(api.get("/resources/no-such-resource/days", params={"from": date(1), "to": date(0)}), 404, "not_found")
    refused(api.post("/bookings/no-such-booking/move", user="ana", json=[]), 404, "not_found")
    refused(api.post("/bookings/no-such-booking/transfer", user="ana", json=[]), 404, "not_found")
    refused(api.patch("/series/no-such-series", user="ana", json=[]), 404, "not_found")
    refused(api.post("/series/no-such-series/extend", user="ana", json=[]), 404, "not_found")
    refused(api.post(f"/groups/{unique('none').replace(' ', '-')}/bookings", user="ana", json=[]), 404, "not_found")


def test_requests_for_a_user_of_this_rung_need_one_before_anything_else(api):
    refused(api.post("/resources/no-such-resource/waiting", json=[]), 401, "user_required")
    refused(api.post("/waiting/no-such-entry/withdraw"), 401, "user_required")
    refused(api.post("/bookings/no-such-booking/move", json=[]), 401, "user_required")
    refused(api.post("/bookings/no-such-booking/transfer", user="", json=[]), 401, "user_required")
    refused(api.patch("/series/no-such-series", json=[]), 401, "user_required")
    refused(api.post("/series/no-such-series/extend", json=[]), 401, "user_required")
    refused(api.post("/groups/no-such-group/bookings", json=[]), 401, "user_required")
    refused(api.post("/users/ana/bookings/cancel", json=[]), 401, "user_required")
