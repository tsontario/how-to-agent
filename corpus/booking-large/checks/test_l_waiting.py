"""R-070 to R-075: the waiting list."""

import pytest

from helpers import ID, at, ok, refused
from large import (alter, call_off, cancel_many, close, entry, entry_view, fetch, held, no_overlaps, queue, relocate, reserve, waiting,
                   waiting_of, whole, withdraw)
from medium import change, history, repeat, retire, room, someone, together


def as_fulfilled(waiting_entry, booking_id):
    return {**entry_view(waiting_entry), "status": "fulfilled", "booking_id": booking_id}


@pytest.mark.req("R-070")
def test_a_user_can_join_the_waiting_list_when_a_booking_is_in_the_way(api):
    resource = room(api)
    booking = whole(ok(reserve(api, resource, at(9), at(10), user="ana"), 201))
    joined = ok(queue(api, resource, at(9, 30), at(10, 30), user="zoe", title="  Wanted  "), 201)
    assert ID.match(joined["id"])
    assert entry_view(joined) == {"id": joined["id"], "resource_id": resource["id"], "user_id": "zoe", "title": "Wanted",
                                  "start": at(9, 30), "end": at(10, 30), "status": "waiting", "booking_id": None}
    assert entry(api, joined) == entry_view(joined)
    assert held(api, resource) == [booking]
    again = ok(queue(api, resource, at(9, 30), at(10, 30), user="zoe"), 201)
    assert again["id"] != joined["id"]
    assert ok(queue(api, resource, at(9), at(10), user="ana"), 201)["user_id"] == "ana"


@pytest.mark.req("R-070")
def test_joining_is_refused_when_nothing_is_in_the_way(api):
    resource = room(api)
    refused(queue(api, resource, at(9), at(10)), 409, "not_needed")
    booking = ok(reserve(api, resource, at(9), at(10)), 201)
    refused(queue(api, resource, at(10), at(11)), 409, "not_needed")
    refused(queue(api, resource, at(8), at(9)), 409, "not_needed")
    ok(call_off(api, booking))
    refused(queue(api, resource, at(9), at(10)), 409, "not_needed")
    assert waiting(api, resource) == []


@pytest.mark.req("R-070")
def test_joining_is_checked_as_a_new_booking_would_be(api):
    resource = room(api, opens="08:00", closes="18:00", min_minutes=30, max_minutes=120)
    ok(reserve(api, resource, at(9), at(10)), 201)
    ok(reserve(api, resource, at(13), at(13, 30)), 201)
    ok(close(api, resource, at(14), at(15)), 201)
    path = f"/resources/{resource['id']}/waiting"
    refused(api.post(path, json={"title": "Wanted", "start": at(9), "end": at(10)}), 401, "user_required")
    refused(api.post(path, user="zoe", json={"title": "Wanted", "start": at(9)}), 400, "invalid_request")
    refused(api.post(path, user="zoe", json={"title": "Wanted", "start": 9, "end": at(10)}), 400, "invalid_request")
    refused(queue(api, resource, title=" "), 422, "invalid_title")
    refused(queue(api, resource, start="noon"), 422, "invalid_time")
    refused(queue(api, resource, at(9, 5), at(10)), 422, "invalid_interval")
    refused(queue(api, resource, at(9, day=-40), at(10, day=-40)), 422, "in_the_past")
    refused(queue(api, resource, at(9), at(9, 15)), 422, "too_short")
    refused(queue(api, resource, at(9), at(11, 15)), 422, "too_long")
    refused(queue(api, resource, at(7, 30), at(9, 30)), 422, "outside_hours")
    refused(queue(api, resource, at(13), at(14, 30)), 422, "closed")
    refused(api.post("/resources/no-such-resource/waiting", user="zoe", json={}), 404, "not_found")
    assert waiting(api, resource) == []
    ok(retire(api, resource))
    refused(queue(api, resource, at(9), at(10)), 409, "resource_retired")
    assert waiting(api, resource) == []


@pytest.mark.req("R-070")
def test_a_user_at_a_limit_can_still_join(api):
    resource = room(api, daily_limit=1)
    ok(reserve(api, resource, at(9), at(10), user="ben"), 201)
    ok(reserve(api, resource, at(12), at(13), user="zoe"), 201)
    assert ok(queue(api, resource, at(9), at(10), user="zoe"), 201)["status"] == "waiting"
    refused(queue(api, resource, at(15), at(16), user="zoe"), 409, "not_needed")


@pytest.mark.req("R-071")
def test_a_cancelled_booking_goes_to_the_first_in_line(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    first = ok(queue(api, resource, at(9), at(10), user="zoe", title="First"), 201)
    second = ok(queue(api, resource, at(9, 30), at(10, 30), user="yan", title="Second"), 201)
    ok(call_off(api, booking))
    got = entry(api, first)
    assert got == as_fulfilled(first, got["booking_id"]) and ID.match(got["booking_id"])
    assert fetch(api, {"id": got["booking_id"]}) == {
        "id": got["booking_id"], "resource_id": resource["id"], "user_id": "zoe", "title": "First", "start": at(9), "end": at(10),
        "status": "active", "series_id": None, "party_size": 1, "notes": ""}
    assert [booking["id"] for booking in held(api, resource)] == [got["booking_id"]]
    assert entry(api, second) == entry_view(second)
    assert waiting(api, resource) == [entry_view(second)]


@pytest.mark.req("R-071")
def test_a_booking_that_changes_its_time_frees_its_place(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(11), user="ana"), 201)
    early = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    late = ok(queue(api, resource, at(10, 30), at(11, 30), user="yan"), 201)
    ok(alter(api, booking, title="Same place"))
    assert waiting(api, resource) == [entry_view(early), entry_view(late)]
    ok(alter(api, booking, start=at(10)))
    assert entry(api, early)["status"] == "fulfilled" and entry(api, late)["status"] == "waiting"
    ok(alter(api, booking, start=at(13), end=at(14)))
    assert entry(api, late)["status"] == "fulfilled"
    assert [(found["user_id"], found["start"], found["end"]) for found in held(api, resource)] == [
        ("zoe", at(9), at(10)), ("yan", at(10, 30), at(11, 30)), ("ana", at(13), at(14))]


@pytest.mark.req("R-071")
def test_a_booking_that_moves_to_another_resource_frees_its_place(api):
    here, there = room(api), room(api)
    booking = ok(reserve(api, here, at(9), at(10), user="ana"), 201)
    ok(reserve(api, there, at(13), at(14), user="ben"), 201)
    wanted = ok(queue(api, here, at(9), at(10), user="zoe"), 201)
    elsewhere = ok(queue(api, there, at(13), at(14), user="yan"), 201)
    ok(relocate(api, booking, there))
    got = entry(api, wanted)
    assert got["status"] == "fulfilled"
    assert [found["id"] for found in held(api, here)] == [got["booking_id"]]
    assert entry(api, elsewhere) == entry_view(elsewhere)


@pytest.mark.req("R-071")
def test_an_entry_whose_booking_would_be_refused_stays_waiting(api):
    resource = room(api, daily_limit=1)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    own = ok(reserve(api, resource, at(12), at(13), user="zoe"), 201)
    limited = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    closed = ok(queue(api, resource, at(9), at(11), user="yan"), 201)
    free = ok(queue(api, resource, at(9, 30), at(10), user="xia"), 201)
    ok(close(api, resource, at(10), at(11)), 201)
    ok(call_off(api, booking))
    assert entry(api, limited) == entry_view(limited)
    assert entry(api, closed) == entry_view(closed)
    assert entry(api, free)["status"] == "fulfilled"
    ok(call_off(api, own, user="zoe"))
    assert entry(api, limited) == entry_view(limited)
    assert [found["user_id"] for found in held(api, resource)] == ["xia"]
    assert waiting(api, resource) == [entry_view(limited), entry_view(closed)]


@pytest.mark.req("R-071")
def test_entries_of_a_retired_resource_stay_waiting(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    ok(retire(api, resource))
    ok(call_off(api, booking))
    assert entry(api, wanted) == entry_view(wanted)
    assert held(api, resource) == []


@pytest.mark.req("R-071")
def test_a_cancelled_series_frees_each_of_its_places(api):
    resource = room(api)
    series = ok(repeat(api, resource, user="ana", count=3), 201)
    today = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    later = ok(queue(api, resource, at(9, 30, day=2), at(10, 30, day=2), user="yan"), 201)
    ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert entry(api, today)["status"] == "fulfilled" and entry(api, later)["status"] == "fulfilled"
    assert [(found["user_id"], found["start"]) for found in held(api, resource)] == [("zoe", at(9)), ("yan", at(9, 30, day=2))]


@pytest.mark.req("R-071")
def test_bookings_cancelled_by_one_request_are_all_gone_before_the_waiting_list_is_gone_through(api):
    resource, user = room(api), someone()
    ok(reserve(api, resource, at(9), at(10), user=user), 201)
    ok(reserve(api, resource, at(10), at(11), user=user), 201)
    both = ok(queue(api, resource, at(9), at(11), user="zoe"), 201)
    half = ok(queue(api, resource, at(9), at(10), user="yan"), 201)
    assert len(ok(cancel_many(api, user))) == 2
    assert entry(api, both)["status"] == "fulfilled"
    assert entry(api, half) == entry_view(half)
    assert [(found["user_id"], found["start"], found["end"]) for found in held(api, resource)] == [("zoe", at(9), at(11))]


@pytest.mark.req("R-072")
def test_a_booking_made_from_a_waiting_entry_is_a_booking_like_any_other(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    first = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    second = ok(queue(api, resource, at(9), at(10), user="yan"), 201)
    ok(call_off(api, booking))
    made = {"id": entry(api, first)["booking_id"]}
    assert [(found["action"], found["by"], found["changes"]) for found in history(api, made)] == [("created", "zoe", {})]
    refused(reserve(api, resource, at(9, 30), at(10, 30), user="ben"), 409, "conflict")
    refused(call_off(api, made, user="ana"), 403, "forbidden")
    assert ok(alter(api, made, user="zoe", title="Mine now"))["title"] == "Mine now"
    assert ok(call_off(api, made, user="zoe"))["status"] == "cancelled"
    got = entry(api, second)
    assert got["status"] == "fulfilled" and got["booking_id"] != made["id"]
    assert [found["user_id"] for found in held(api, resource)] == ["yan"]
    assert entry(api, first)["booking_id"] == made["id"]


@pytest.mark.req("R-072")
def test_a_booking_made_from_a_waiting_entry_counts_for_the_entries_after_it(api):
    resource, user = room(api, daily_limit=2), someone()
    ok(reserve(api, resource, at(9), at(10), user=user), 201)
    ok(reserve(api, resource, at(11), at(12), user=user), 201)
    ok(reserve(api, resource, at(14), at(15), user="zoe"), 201)
    first = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    second = ok(queue(api, resource, at(11), at(12), user="zoe"), 201)
    third = ok(queue(api, resource, at(11), at(12), user="yan"), 201)
    ok(cancel_many(api, user))
    assert entry(api, first)["status"] == "fulfilled"
    assert entry(api, second) == entry_view(second)
    assert entry(api, third)["status"] == "fulfilled"
    assert [(found["user_id"], found["start"]) for found in held(api, resource)] == [("zoe", at(9)), ("yan", at(11)), ("zoe", at(14))]


@pytest.mark.req("R-058")
def test_a_booking_made_from_a_waiting_entry_is_for_one_person_and_has_no_notes(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), party_size=7, notes="for the board"), 201)
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    ok(call_off(api, booking))
    made = fetch(api, {"id": entry(api, wanted)["booking_id"]})
    assert (made["party_size"], made["notes"]) == (1, "")


@pytest.mark.req("R-073")
def test_a_waiting_entry_can_be_withdrawn(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    behind = ok(queue(api, resource, at(9), at(10), user="yan"), 201)
    refused(api.post(f"/waiting/{wanted['id']}/withdraw"), 401, "user_required")
    refused(withdraw(api, wanted, user="yan"), 403, "forbidden")
    refused(withdraw(api, wanted, user="ana"), 403, "forbidden")
    assert entry(api, wanted) == entry_view(wanted)
    assert entry_view(ok(withdraw(api, wanted, user="zoe"))) == {**entry_view(wanted), "status": "withdrawn"}
    assert entry(api, wanted) == {**entry_view(wanted), "status": "withdrawn"}
    refused(withdraw(api, wanted, user="zoe"), 409, "not_waiting")
    refused(withdraw(api, wanted, user="yan"), 403, "forbidden")
    ok(call_off(api, booking))
    assert entry(api, wanted) == {**entry_view(wanted), "status": "withdrawn"}
    assert entry(api, behind)["status"] == "fulfilled"
    assert [found["user_id"] for found in held(api, resource)] == ["yan"]


@pytest.mark.req("R-073")
def test_a_fulfilled_entry_cannot_be_withdrawn(api):
    resource = room(api)
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    wanted = ok(queue(api, resource, at(9), at(10), user="zoe"), 201)
    ok(call_off(api, booking))
    refused(withdraw(api, wanted, user="zoe"), 409, "not_waiting")
    assert entry(api, wanted)["status"] == "fulfilled"
    assert len(held(api, resource)) == 1
    refused(api.post("/waiting/no-such-entry/withdraw", user="zoe"), 404, "not_found")
    refused(api.post("/waiting/no-such-entry/withdraw"), 401, "user_required")


@pytest.mark.req("R-074")
def test_waiting_entries_can_be_fetched_and_listed(api):
    resource, other, user = room(api), room(api), someone()
    booking = ok(reserve(api, resource, at(9), at(10), user="ana"), 201)
    ok(reserve(api, other, at(9), at(10), user="ana"), 201)
    first = entry_view(ok(queue(api, resource, at(9), at(10), user=user), 201))
    second = entry_view(ok(queue(api, resource, at(9), at(10), user="yan"), 201))
    third = entry_view(ok(queue(api, other, at(9), at(10), user=user), 201))
    fourth = entry_view(ok(queue(api, resource, at(9, 30), at(10, 30), user=user), 201))
    assert waiting(api, resource) == [first, second, fourth]
    assert waiting(api, other) == [third]
    assert waiting_of(api, user) == [first, third, fourth]
    ok(withdraw(api, fourth, user=user))
    ok(call_off(api, booking))
    made = entry(api, first)["booking_id"]
    assert waiting(api, resource) == [second]
    assert waiting_of(api, user) == [as_fulfilled(first, made), third, {**fourth, "status": "withdrawn"}]
    assert entry(api, fourth) == {**fourth, "status": "withdrawn"}
    assert waiting_of(api, someone()) == [] and waiting(api, room(api)) == []


@pytest.mark.req("R-016", "R-074")
def test_an_unknown_waiting_entry_or_resource_is_not_found(api):
    refused(api.get("/waiting/no-such-entry"), 404, "not_found")
    refused(api.get("/resources/no-such-resource/waiting"), 404, "not_found")


@pytest.mark.req("R-075")
def test_no_entry_is_fulfilled_twice_when_bookings_are_cancelled_together(api):
    for _ in range(4):
        resource = room(api)
        owners, waiters = [someone() for _ in range(4)], [someone() for _ in range(4)]
        bookings = [ok(reserve(api, resource, at(9 + n), at(10 + n), user=owners[n]), 201) for n in range(4)]
        entries = [ok(queue(api, resource, at(9 + n), at(10 + n), user=waiters[n]), 201) for n in range(4)]
        responses = together([lambda n=n: call_off(api, bookings[n], user=owners[n]) for n in range(4)])
        assert [response.status_code for response in responses] == [200] * 4
        now = held(api, resource)
        assert [(found["user_id"], found["start"]) for found in now] == [(waiters[n], at(9 + n)) for n in range(4)]
        assert no_overlaps(now)
        assert [entry(api, found) for found in entries] == [as_fulfilled(entries[n], now[n]["id"]) for n in range(4)]
