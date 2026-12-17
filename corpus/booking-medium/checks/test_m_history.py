"""R-035: the history of a Booking."""

from datetime import datetime, timedelta, timezone

import pytest

from helpers import FORMAT, at, ok, refused
from medium import actions, book, history, move, repeat, retire, room


def moment(text):
    return datetime.strptime(text, FORMAT).replace(tzinfo=timezone.utc)


@pytest.mark.req("R-035")
def test_a_history_begins_with_the_creation(api):
    before = datetime.now(timezone.utc).replace(microsecond=0)
    booking = ok(book(api, room(api), user="ana"), 201)
    after = datetime.now(timezone.utc)
    entries = history(api, booking)
    assert len(entries) == 1
    assert {key: entries[0][key] for key in ("action", "by", "changes")} == {"action": "created", "by": "ana", "changes": {}}
    assert before - timedelta(seconds=2) <= moment(entries[0]["at"]) <= after + timedelta(seconds=2)


@pytest.mark.req("R-035")
def test_a_change_names_each_altered_field_with_its_value_before_and_after(api):
    booking = ok(book(api, room(api), at(9), at(10), title="Planning"), 201)
    ok(move(api, booking, title="  Review "))
    ok(move(api, booking, start=at(11), end=at(12)))
    ok(move(api, booking, title="Retro", end=at(13)))
    entries = history(api, booking)
    assert [entry["action"] for entry in entries] == ["created", "changed", "changed", "changed"]
    assert [entry["by"] for entry in entries] == ["ana"] * 4
    assert entries[1]["changes"] == {"title": {"from": "Planning", "to": "Review"}}
    assert entries[2]["changes"] == {"start": {"from": at(9), "to": at(11)}, "end": {"from": at(10), "to": at(12)}}
    assert entries[3]["changes"] == {"title": {"from": "Review", "to": "Retro"}, "end": {"from": at(12), "to": at(13)}}
    assert [moment(entry["at"]) for entry in entries] == sorted(moment(entry["at"]) for entry in entries)


@pytest.mark.req("R-035")
def test_a_change_that_alters_nothing_adds_no_entry(api):
    booking = ok(book(api, room(api), at(9), at(10), title="Planning"), 201)
    ok(move(api, booking, title="Planning"))
    ok(move(api, booking, title="  Planning  ", start=at(9), end=at(10)))
    assert actions(api, booking) == ["created"]
    ok(move(api, booking, title="Planning", start=at(9), end=at(10, 30)))
    assert history(api, booking)[1]["changes"] == {"end": {"from": at(10), "to": at(10, 30)}}
    assert actions(api, booking) == ["created", "changed"]


@pytest.mark.req("R-016", "R-035")
def test_a_refused_request_adds_no_entry(api):
    resource = room(api)
    booking = ok(book(api, resource, at(9), at(10)), 201)
    ok(book(api, resource, at(11), at(12), user="ben"), 201)
    refused(move(api, booking, user="ben", title="Mine"), 403, "forbidden")
    refused(move(api, booking, start=at(11), end=at(12)), 409, "conflict")
    refused(move(api, booking, title=""), 422, "invalid_title")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ben"), 403, "forbidden")
    assert actions(api, booking) == ["created"]
    ok(api.post(f"/bookings/{booking['id']}/cancel", user="ana"))
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ana"), 409, "already_cancelled")
    refused(move(api, booking, title="Late"), 409, "already_cancelled")
    assert actions(api, booking) == ["created", "cancelled"]


@pytest.mark.req("R-035")
def test_cancelling_adds_one_entry(api):
    booking = ok(book(api, room(api), user="ben"), 201)
    ok(api.post(f"/bookings/{booking['id']}/cancel", user="ben"))
    last = history(api, booking)[-1]
    assert {key: last[key] for key in ("action", "by", "changes")} == {"action": "cancelled", "by": "ben", "changes": {}}
    assert actions(api, booking) == ["created", "cancelled"]


@pytest.mark.req("R-033", "R-035")
def test_cancelling_a_series_adds_an_entry_to_each_booking_it_cancels(api):
    series = ok(repeat(api, room(api), count=3), 201)
    first, second, third = series["bookings"]
    ok(move(api, first, title="Kick-off"))
    ok(api.post(f"/bookings/{second['id']}/cancel", user="ana"))
    ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert actions(api, first) == ["created", "changed", "cancelled"]
    assert actions(api, second) == ["created", "cancelled"]
    assert actions(api, third) == ["created", "cancelled"]
    ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert actions(api, third) == ["created", "cancelled"]
    assert history(api, third)[-1]["by"] == "ana"


@pytest.mark.req("R-016", "R-035")
def test_a_history_belongs_to_a_booking_that_exists(api):
    refused(api.get("/bookings/no-such-booking/history"), 404, "not_found")
    resource = room(api)
    booking = ok(book(api, resource), 201)
    ok(retire(api, resource))
    ok(move(api, booking, title="After retiring"))
    assert actions(api, booking) == ["created", "changed"]
