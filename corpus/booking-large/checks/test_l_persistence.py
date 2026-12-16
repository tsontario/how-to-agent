"""R-094: everything this rung adds is still there when the service starts again."""

import pytest

from helpers import ok, refused, unique
from large import (alter, call_off, close, closure_view, closures, entry, entry_view, extend, extras, fetch, hand, label, log, on, queue,
                   relocate, reserve, reserve_in, retitle, rules, version_of, waiting, waiting_of, whole, withdraw)
from medium import change, history, repeat, room, see, series_view, someone

pytestmark = pytest.mark.req("R-094")
after_restart = pytest.mark.phase("after_restart")


def store(api):
    """Something of every kind this rung adds. Used again by the checks on upgrades."""
    group, waiter = label("kept"), someone("waiter")
    fitted = ok(api.post("/resources", user="ana", json={
        "name": unique("Kept Fitted"), "min_minutes": 30, "max_minutes": 120, "min_notice_minutes": 60, "max_days_ahead": 300,
        "weekly_limit": 2, "capacity": 6, "features": ["tv", "phone"], "group": group}), 201)
    fitted = ok(change(api, fitted, user="ben", capacity=8))
    plain = room(api, "Kept Open")
    closure = closure_view(ok(close(api, fitted, on(3, 12), on(3, 14), title="Kept shut"), 201))
    travelled = ok(reserve(api, plain, on(1, 9), on(1, 10), user="ana", party_size=4, notes="Bring\nthe adapter"), 201)
    ok(alter(api, travelled, title="Review"))
    ok(relocate(api, travelled, fitted))
    travelled = ok(hand(api, travelled, "ben"))
    blocker = whole(ok(reserve(api, plain, on(2, 9), on(2, 10), user="ana"), 201))
    passing = ok(reserve(api, plain, on(2, 11), on(2, 12), user="ana"), 201)
    still = ok(queue(api, plain, on(2, 9), on(2, 10), user=waiter, title="Kept waiting"), 201)
    gone = ok(queue(api, plain, on(2, 9), on(2, 10), user=waiter), 201)
    done = ok(queue(api, plain, on(2, 11), on(2, 12), user=waiter), 201)
    ok(withdraw(api, gone, user=waiter))
    ok(call_off(api, passing))
    series = ok(repeat(api, plain, user="ana", start=on(0, 15), end=on(0, 16), repeat="weekly", count=2), 201)
    ok(retitle(api, series, "Kept sync"))
    series = ok(extend(api, series, 1))
    return {"group": group, "waiter": waiter, "fitted": fitted, "plain": plain, "closure": closure, "travelled": whole(travelled),
            "version": travelled["version"], "history": history(api, travelled), "log": log(api, fitted), "blocker": blocker,
            "entries": [entry(api, found) for found in (still, gone, done)], "series": series_view(series), "title": series["title"]}


def settings_and_histories_are_as_they_were(api, stored):
    fitted = see(api, stored["fitted"])
    assert rules(fitted) == rules(stored["fitted"]) and extras(fitted) == extras(stored["fitted"])
    assert rules(fitted)["weekly_limit"] == 2 and extras(fitted) == {"capacity": 8, "features": ["tv", "phone"], "group": stored["group"]}
    assert log(api, stored["fitted"]) == stored["log"]
    assert [found["action"] for found in stored["log"]] == ["created", "changed"]
    assert [found["id"] for found in ok(api.get("/resources", params={"group": stored["group"]}))] == [stored["fitted"]["id"]]


def closures_are_as_they_were(api, stored):
    closure = stored["closure"]
    assert closure_view(ok(api.get(f"/closures/{closure['id']}"))) == closure
    assert closures(api, stored["fitted"]) == [closure]
    refused(reserve(api, stored["fitted"], closure["start"], closure["end"], user=someone()), 422, "closed")


def bookings_and_versions_are_as_they_were(api, stored):
    travelled = stored["travelled"]
    assert fetch(api, travelled) == travelled
    assert (travelled["user_id"], travelled["resource_id"], travelled["party_size"], travelled["notes"]) == (
        "ben", stored["fitted"]["id"], 4, "Bring\nthe adapter")
    assert version_of(api, travelled) == stored["version"] == 4
    assert history(api, travelled) == stored["history"]
    assert [found["action"] for found in stored["history"]] == ["created", "changed", "moved", "transferred"]
    refused(alter(api, travelled, user="ben", version=3, title="Too late"), 409, "stale")


def waiting_entries_are_as_they_were(api, stored):
    still, gone, done = stored["entries"]
    assert [entry(api, found) for found in stored["entries"]] == stored["entries"]
    assert [found["status"] for found in stored["entries"]] == ["waiting", "withdrawn", "fulfilled"]
    assert waiting(api, stored["plain"]) == [still]
    assert waiting_of(api, stored["waiter"]) == [still, gone, done]
    made = fetch(api, {"id": done["booking_id"]})
    assert (made["user_id"], made["start"], made["status"]) == (stored["waiter"], done["start"], "active")


def series_are_as_they_were(api, stored):
    series = ok(api.get(f"/series/{stored['series']['id']}"))
    assert series_view(series) == stored["series"] and series["title"] == stored["title"] == "Kept sync"
    assert series["count"] == 3 and [booking["title"] for booking in series["bookings"]] == ["Kept sync"] * 3


def the_waiting_list_still_moves(api, stored):
    still = stored["entries"][0]
    ok(call_off(api, stored["blocker"]))
    got = entry(api, still)
    assert got == {**still, "status": "fulfilled", "booking_id": got["booking_id"]}
    assert fetch(api, {"id": got["booking_id"]})["user_id"] == stored["waiter"]


def rules_still_hold(api, stored):
    fitted, start, end = stored["fitted"], stored["travelled"]["start"], stored["travelled"]["end"]
    refused(reserve(api, fitted, end, end[:14] + "15:00Z", user=someone()), 422, "too_short")
    refused(reserve(api, fitted, stored["closure"]["end"], stored["closure"]["end"][:11] + "15:00:00Z", user=someone(), party_size=9), 422, "over_capacity")
    refused(reserve(api, fitted, start, end, user=someone()), 409, "conflict")
    made = ok(reserve_in(api, stored["group"], stored["closure"]["end"], stored["closure"]["end"][:11] + "15:00:00Z", user=someone()), 201)
    assert made["resource_id"] == fitted["id"]


def test_store_data_before_the_restart(api, state):
    state["large restart"] = store(api)


@after_restart
def test_settings_and_resource_histories_are_as_they_were(api, state):
    settings_and_histories_are_as_they_were(api, state["large restart"])


@after_restart
def test_closures_are_as_they_were(api, state):
    closures_are_as_they_were(api, state["large restart"])


@after_restart
def test_bookings_and_their_versions_are_as_they_were(api, state):
    bookings_and_versions_are_as_they_were(api, state["large restart"])


@after_restart
def test_waiting_entries_are_as_they_were(api, state):
    waiting_entries_are_as_they_were(api, state["large restart"])


@after_restart
def test_series_are_as_they_were(api, state):
    series_are_as_they_were(api, state["large restart"])


@after_restart
def test_the_rules_of_a_resource_still_hold(api, state):
    rules_still_hold(api, state["large restart"])


@after_restart
def test_the_waiting_list_still_moves(api, state):
    the_waiting_list_still_moves(api, state["large restart"])
