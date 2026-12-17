"""R-076 to R-080: moving a Booking to another Resource and handing it over to another User."""

import pytest

from helpers import at, ok, refused
from large import alter, call_off, close, fetch, hand, held, on, relocate, reserve, whole
from medium import history, of_user, repeat, retire, room, series_view, someone, together


@pytest.mark.req("R-076")
def test_a_booking_can_be_moved_to_another_resource(api):
    here, there = room(api), room(api)
    booking = whole(ok(reserve(api, here, at(9), at(10), title="Workshop", party_size=3, notes="keep these"), 201))
    moved = whole(ok(relocate(api, booking, there)))
    assert moved == {**booking, "resource_id": there["id"]}
    assert fetch(api, booking) == moved
    assert held(api, here) == [] and held(api, there) == [moved]
    assert ok(reserve(api, here, at(9), at(10), user="ben"), 201)["resource_id"] == here["id"]
    refused(reserve(api, there, at(9, 30), at(10, 30), user="ben"), 409, "conflict")


@pytest.mark.req("R-076")
def test_a_move_must_pass_the_rules_of_the_new_resource(api):
    here = room(api)
    booking = whole(ok(reserve(api, here, on(2, 9), on(2, 10), party_size=6), 201))

    def target(**fields):
        return room(api, **fields)

    refused(relocate(api, booking, target(opens="10:00", closes="18:00")), 422, "outside_hours")
    refused(relocate(api, booking, target(min_minutes=120)), 422, "too_short")
    refused(relocate(api, booking, target(max_minutes=30)), 422, "too_long")
    refused(relocate(api, booking, target(capacity=5)), 422, "over_capacity")
    refused(relocate(api, booking, target(max_days_ahead=7)), 422, "too_far_ahead")
    closed = target()
    ok(close(api, closed, on(2, 9, 30), on(2, 11)), 201)
    refused(relocate(api, booking, closed), 422, "closed")
    taken = target()
    ok(reserve(api, taken, on(2, 9, 30), on(2, 10, 30), user="ben"), 201)
    refused(relocate(api, booking, taken), 409, "conflict")
    daily = target(daily_limit=1)
    ok(reserve(api, daily, on(2, 14), on(2, 15), user="ana"), 201)
    refused(relocate(api, booking, daily), 409, "limit_reached")
    weekly = target(weekly_limit=1)
    ok(reserve(api, weekly, on(4, 14), on(4, 15), user="ana"), 201)
    refused(relocate(api, booking, weekly), 409, "limit_reached")
    assert fetch(api, booking) == booking and held(api, here) == [booking]
    assert [entry["action"] for entry in history(api, booking)] == ["created"]
    fitting = target(opens="09:00", closes="10:00", min_minutes=60, max_minutes=60, capacity=6, daily_limit=1, weekly_limit=1)
    assert ok(relocate(api, booking, fitting))["resource_id"] == fitting["id"]


@pytest.mark.req("R-076")
def test_a_move_needs_resources_that_exist_and_are_not_retired(api):
    here, there, gone, old = room(api), room(api), room(api), room(api)
    booking = whole(ok(reserve(api, here, at(9), at(10)), 201))
    stuck = whole(ok(reserve(api, old, at(9), at(10)), 201))
    ok(retire(api, gone))
    ok(retire(api, old))
    refused(relocate(api, booking, {"id": "no-such-resource"}), 422, "unknown_resource")
    refused(relocate(api, booking, gone), 409, "resource_retired")
    refused(relocate(api, stuck, there), 409, "resource_retired")
    assert fetch(api, booking) == booking and fetch(api, stuck) == stuck
    assert held(api, there) == []


@pytest.mark.req("R-013", "R-015", "R-016", "R-076")
def test_only_the_user_of_an_active_booking_can_move_it(api):
    here, there = room(api), room(api)
    booking = whole(ok(reserve(api, here, at(9), at(10)), 201))
    path = f"/bookings/{booking['id']}/move"
    refused(api.post(path, json={"resource_id": there["id"]}), 401, "user_required")
    refused(api.post("/bookings/no-such-booking/move", user="ana", json={"resource_id": there["id"]}), 404, "not_found")
    refused(api.post(path, user="ana", json={}), 400, "invalid_request")
    refused(api.post(path, user="ana", json={"resource_id": 5}), 400, "invalid_request")
    refused(relocate(api, booking, there, user="ben"), 403, "forbidden")
    assert fetch(api, booking) == booking
    ok(call_off(api, booking))
    refused(relocate(api, booking, there), 409, "already_cancelled")
    assert held(api, there) == []


@pytest.mark.req("R-077")
def test_a_move_is_recorded_in_the_history(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here, at(9), at(10)), 201)
    ok(relocate(api, booking, there))
    entries = history(api, booking)
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in entries] == [
        ("created", "ana", {}), ("moved", "ana", {"resource_id": {"from": here["id"], "to": there["id"]}})]
    assert whole(ok(relocate(api, booking, there))) == fetch(api, booking)
    assert len(history(api, booking)) == 2
    ok(relocate(api, booking, here))
    assert history(api, booking)[-1]["changes"] == {"resource_id": {"from": there["id"], "to": here["id"]}}
    refused(relocate(api, booking, {"id": "no-such-resource"}), 422, "unknown_resource")
    assert len(history(api, booking)) == 3


@pytest.mark.req("R-077")
def test_a_moved_booking_stays_in_its_series(api):
    here, there = room(api), room(api)
    series = ok(repeat(api, here, count=3), 201)
    moved = ok(relocate(api, series["bookings"][1], there))
    assert moved["series_id"] == series["id"]
    after = series_view(ok(api.get(f"/series/{series['id']}")))
    assert after["resource_id"] == here["id"]
    assert [booking["resource_id"] for booking in after["bookings"]] == [here["id"], there["id"], here["id"]]
    ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert fetch(api, moved)["status"] == "cancelled"


@pytest.mark.req("R-078")
def test_a_booking_can_be_handed_over_to_another_user(api):
    resource, giver, receiver = room(api), someone("giver"), someone("receiver")
    booking = whole(ok(reserve(api, resource, at(9), at(10), user=giver, party_size=2, notes="as agreed"), 201))
    given = whole(ok(hand(api, booking, f"  {receiver}  ", user=giver)))
    assert given == {**booking, "user_id": receiver}
    assert fetch(api, booking) == given
    assert of_user(api, giver) == [] and [found["id"] for found in of_user(api, receiver)] == [booking["id"]]
    refused(alter(api, booking, user=giver, title="Mine"), 403, "forbidden")
    refused(call_off(api, booking, user=giver), 403, "forbidden")
    refused(hand(api, booking, giver, user=giver), 403, "forbidden")
    assert ok(alter(api, booking, user=receiver, title="Theirs"))["title"] == "Theirs"
    assert ok(call_off(api, booking, user=receiver))["status"] == "cancelled"


@pytest.mark.req("R-078")
@pytest.mark.parametrize("user_id", ["", "    ", "u" * 101], ids=["empty", "only spaces", "101 characters"])
def test_a_bad_user_to_hand_over_to_is_refused(api, user_id):
    booking = whole(ok(reserve(api, room(api)), 201))
    refused(hand(api, booking, user_id), 422, "invalid_user")
    assert fetch(api, booking) == booking
    assert ok(hand(api, booking, "u" * 100))["user_id"] == "u" * 100


@pytest.mark.req("R-078")
def test_a_hand_over_counts_against_the_limits_of_the_receiver(api):
    daily, weekly = room(api, daily_limit=1), room(api, weekly_limit=1)
    mine = whole(ok(reserve(api, daily, on(2, 9), on(2, 10), user="ana"), 201))
    ok(reserve(api, daily, on(2, 12), on(2, 13), user="ben"), 201)
    refused(hand(api, mine, "ben"), 409, "limit_reached")
    assert fetch(api, mine) == mine
    assert ok(hand(api, mine, "cho"))["user_id"] == "cho"
    ours = whole(ok(reserve(api, weekly, on(1, 9), on(1, 10), user="ana"), 201))
    ok(reserve(api, weekly, on(4, 9), on(4, 10), user="ben"), 201)
    ok(reserve(api, weekly, on(4, 9, week=1), on(4, 10, week=1), user="dan"), 201)
    refused(hand(api, ours, "ben"), 409, "limit_reached")
    assert fetch(api, ours) == ours
    assert ok(hand(api, ours, "dan"))["user_id"] == "dan"
    assert [entry["action"] for entry in history(api, mine)] == ["created", "transferred"]


@pytest.mark.req("R-078")
def test_a_booking_on_a_retired_resource_can_still_be_handed_over(api):
    resource = room(api)
    booking = ok(reserve(api, resource), 201)
    ok(retire(api, resource))
    assert ok(hand(api, booking, "ben"))["user_id"] == "ben"
    assert ok(call_off(api, booking, user="ben"))["status"] == "cancelled"


@pytest.mark.req("R-013", "R-015", "R-016", "R-078")
def test_only_the_user_of_an_active_booking_can_hand_it_over(api):
    booking = whole(ok(reserve(api, room(api)), 201))
    path = f"/bookings/{booking['id']}/transfer"
    refused(api.post(path, json={"user_id": "ben"}), 401, "user_required")
    refused(api.post("/bookings/no-such-booking/transfer", user="ana", json={"user_id": "ben"}), 404, "not_found")
    refused(api.post(path, user="ana", json={}), 400, "invalid_request")
    refused(api.post(path, user="ana", json={"user_id": 7}), 400, "invalid_request")
    refused(hand(api, booking, "ben", user="ben"), 403, "forbidden")
    refused(hand(api, booking, "", user="ben"), 403, "forbidden")
    assert fetch(api, booking) == booking
    ok(call_off(api, booking))
    refused(hand(api, booking, "ben"), 409, "already_cancelled")
    refused(hand(api, booking, ""), 409, "already_cancelled")


@pytest.mark.req("R-079")
def test_a_hand_over_is_recorded_in_the_history(api):
    booking = ok(reserve(api, room(api)), 201)
    ok(hand(api, booking, "ben"))
    entries = history(api, booking)
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in entries] == [
        ("created", "ana", {}), ("transferred", "ana", {"user_id": {"from": "ana", "to": "ben"}})]
    assert whole(ok(hand(api, booking, " ben ", user="ben"))) == fetch(api, booking)
    assert len(history(api, booking)) == 2
    ok(hand(api, booking, "cho", user="ben"))
    last = history(api, booking)[-1]
    assert (last["action"], last["by"], last["changes"]) == ("transferred", "ben", {"user_id": {"from": "ben", "to": "cho"}})


@pytest.mark.req("R-079")
def test_a_booking_that_is_handed_over_stays_in_its_series(api):
    resource = room(api)
    series = ok(repeat(api, resource, user="ana", count=3), 201)
    given = ok(hand(api, series["bookings"][1], "ben"))
    assert given["series_id"] == series["id"] and given["user_id"] == "ben"
    after = series_view(ok(api.get(f"/series/{series['id']}")))
    assert after["user_id"] == "ana"
    assert [booking["user_id"] for booking in after["bookings"]] == ["ana", "ben", "ana"]
    refused(api.post(f"/series/{series['id']}/cancel", user="ben"), 403, "forbidden")
    cancelled = ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert [booking["status"] for booking in cancelled["bookings"]] == ["cancelled"] * 3
    last = history(api, given)[-1]
    assert (last["action"], last["by"]) == ("cancelled", "ana")


@pytest.mark.req("R-080")
def test_only_one_of_several_moves_to_the_same_place_succeeds(api):
    for _ in range(3):
        target, users = room(api), [someone() for _ in range(4)]
        bookings = [ok(reserve(api, room(api), at(9, 15 * n), at(10, 15 * n), user=users[n]), 201) for n in range(4)]
        responses = together([lambda n=n: relocate(api, bookings[n], target, user=users[n]) for n in range(4)])
        assert sorted(response.status_code for response in responses) == [200] + [409] * 3
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "conflict")
        assert len(held(api, target)) == 1


@pytest.mark.req("R-080")
def test_a_move_and_new_bookings_made_together_never_overlap(api):
    for _ in range(3):
        target, users = room(api), [someone() for _ in range(6)]
        bookings = [ok(reserve(api, room(api), at(9), at(10), user=users[n]), 201) for n in range(3)]
        calls = [lambda n=n: relocate(api, bookings[n], target, user=users[n]) for n in range(3)]
        calls += [lambda n=n: reserve(api, target, at(9, 30), at(10, 30), user=users[n]) for n in range(3, 6)]
        responses = together(calls)
        assert sorted(response.status_code for response in responses)[:2] in ([200, 409], [201, 409])
        assert sum(response.status_code in (200, 201) for response in responses) == 1
        assert len(held(api, target)) == 1
