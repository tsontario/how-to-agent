"""R-043: everything this rung adds is still there when the service starts again."""

import pytest

from helpers import at, ok, refused, unique
from medium import book, full, history, listed, move, repeat, retire, room, see, series_view, settings

pytestmark = pytest.mark.req("R-043")
after_restart = pytest.mark.phase("after_restart")


def store(api):
    """Something of every kind this rung adds. Used again by the checks on upgrades."""
    timed = room(api, "Kept Timed", opens="08:00", closes="18:00", daily_limit=1)
    gone = room(api, "Kept Gone")
    left = full(ok(book(api, gone, at(9), at(10), user="ben"), 201))
    gone = ok(retire(api, gone))
    plain = room(api, "Kept Plain")
    series = ok(repeat(api, plain, user="ana", start=at(9), end=at(10), repeat="weekly", count=3), 201)
    ok(move(api, series["bookings"][0], title="Kick-off", end=at(11)))
    ok(api.post(f"/bookings/{series['bookings'][1]['id']}/cancel", user="ana"))
    series = series_view(ok(api.get(f"/series/{series['id']}")))
    key = unique("key")
    keyed = full(ok(book(api, timed, at(9), at(10), user="ana", key=key), 201))
    return {"timed": timed, "gone": gone, "plain": plain, "left": left, "series": series, "key": key, "keyed": keyed,
            "histories": {booking["id"]: history(api, booking) for booking in series["bookings"] + [keyed, left]}}


def settings_are_as_they_were(api, stored):
    for name in ("timed", "gone", "plain"):
        assert settings(see(api, stored[name])) == settings(stored[name])
    everything = [resource["id"] for resource in ok(api.get("/resources", params={"include_retired": "true"}))]
    listed_now = [resource["id"] for resource in ok(api.get("/resources"))]
    assert stored["gone"]["id"] in everything and stored["gone"]["id"] not in listed_now
    assert stored["timed"]["id"] in listed_now


def rules_still_hold(api, stored):
    timed, gone = stored["timed"], stored["gone"]
    refused(book(api, gone, at(11), at(12)), 409, "resource_retired")
    refused(book(api, timed, at(6), at(7), user="ben"), 422, "outside_hours")
    refused(book(api, timed, at(11), at(12), user="ana"), 409, "limit_reached")
    assert listed(api, gone) == [stored["left"]]


def series_and_histories_are_as_they_were(api, stored):
    series = stored["series"]
    assert series_view(ok(api.get(f"/series/{series['id']}"))) == series
    for booking in series["bookings"] + [stored["keyed"], stored["left"]]:
        assert full(ok(api.get(f"/bookings/{booking['id']}"))) == booking
        assert history(api, booking) == stored["histories"][booking["id"]]
    assert [booking["status"] for booking in series["bookings"]] == ["active", "cancelled", "active"]


def used_keys_still_count(api, stored):
    again = ok(book(api, stored["timed"], at(13), at(14), user="ana", key=stored["key"]), 200)
    assert full(again) == stored["keyed"]
    assert listed(api, stored["timed"]) == [stored["keyed"]]


def test_store_data_before_the_restart(api, state):
    state["medium restart"] = store(api)


@after_restart
def test_settings_are_as_they_were(api, state):
    settings_are_as_they_were(api, state["medium restart"])


@after_restart
def test_the_rules_of_each_resource_still_hold(api, state):
    rules_still_hold(api, state["medium restart"])


@after_restart
def test_series_and_histories_are_as_they_were(api, state):
    series_and_histories_are_as_they_were(api, state["medium restart"])


@after_restart
def test_used_keys_still_count(api, state):
    used_keys_still_count(api, state["medium restart"])


@after_restart
def test_a_series_can_still_be_cancelled(api, state):
    series = state["medium restart"]["series"]
    after = ok(api.post(f"/series/{series['id']}/cancel", user="ana"))
    assert [booking["status"] for booking in after["bookings"]] == ["cancelled"] * 3
    last = series["bookings"][2]
    assert [entry["action"] for entry in history(api, last)] == ["created", "cancelled"]
