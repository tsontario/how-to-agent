"""Requirement change 3: opening hours by weekday."""

import pytest

from helpers import ok, refused, spans, unique
from large import (alter, call_off, date_on, days, entry, entry_view, extend, family, fetch, free_in, held, ids, label, log, on, queue,
                   relocate, reserve, reserve_in, whole)
from medium import change, next_free, repeat, room, see, settings
from test_l_persistence import (bookings_and_versions_are_as_they_were, closures_are_as_they_were, rules_still_hold,
                                series_are_as_they_were, settings_and_histories_are_as_they_were, store, the_waiting_list_still_moves,
                                waiting_entries_are_as_they_were)

pytestmark = pytest.mark.since("week")
after_upgrade = pytest.mark.phase("after_upgrade")
after_restart = pytest.mark.phase("after_restart")
DAYTIME = {"opens": "08:00", "closes": "18:00"}


def week(**days_given):
    """A week that is open from 08:00 to 18:00 on every day not given."""
    return {**{day: DAYTIME for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}, **days_given}


# Monday to Thursday 08:00 to 18:00, Friday until 16:00, Saturday 10:00 to 14:00, closed on Sunday.
OFFICE = week(fri={"opens": "08:00", "closes": "16:00"}, sat={"opens": "10:00", "closes": "14:00"}, sun=None)


@pytest.mark.req("R-095")
def test_a_resource_has_no_week_unless_one_is_given(api):
    assert room(api)["week"] is None
    resource = room(api, week=OFFICE)
    assert resource["week"] == OFFICE
    assert see(api, resource)["week"] == OFFICE
    assert next(found for found in ok(api.get("/resources")) if found["id"] == resource["id"])["week"] == OFFICE
    whole_days = week(mon={"opens": "00:00", "closes": "24:00"}, tue={"opens": "23:45", "closes": "24:00"})
    assert room(api, week=whole_days)["week"] == whole_days
    shut = {day: None for day in OFFICE}
    assert room(api, week=shut)["week"] == shut


@pytest.mark.req("R-095")
def test_a_week_is_replaced_whole_and_can_be_taken_away(api):
    resource = room(api, week=OFFICE, opens="06:00", closes="22:00", daily_limit=1)
    other = week(mon=None, sun={"opens": "09:00", "closes": "12:00"})
    after = ok(change(api, resource, week=other))
    assert after["week"] == other and settings(after) == settings(resource)
    assert ok(change(api, resource, daily_limit=2))["week"] == other
    assert ok(change(api, resource, week=None))["week"] is None
    assert see(api, resource)["week"] is None and (see(api, resource)["opens"], see(api, resource)["closes"]) == ("06:00", "22:00")


BAD_WEEKS = {
    "a day is missing": {day: hours for day, hours in OFFICE.items() if day != "wed"}, "no days at all": {},
    "closing before opening": week(mon={"opens": "18:00", "closes": "08:00"}), "closing at opening": week(tue={"opens": "08:00", "closes": "08:00"}),
    "a time off the quarter hours": week(wed={"opens": "08:10", "closes": "18:00"}),
    "a time with no leading zero": week(thu={"opens": "8:00", "closes": "18:00"}), "opening at 24:00": week(fri={"opens": "24:00", "closes": "24:00"}),
    "a day with no closing time": week(sat={"opens": "08:00"}), "a day with nulls for its times": week(sun={"opens": None, "closes": None}),
    "a day given as text": week(mon="closed"), "a time given as a number": week(tue={"opens": 8, "closes": 18}),
}


@pytest.mark.req("R-095")
@pytest.mark.parametrize("bad", BAD_WEEKS.values(), ids=BAD_WEEKS.keys())
def test_a_bad_week_is_refused(api, bad):
    name = unique("Weekly")
    refused(api.post("/resources", json={"name": name, "week": bad}), 422, "invalid_hours")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]
    resource = room(api, week=OFFICE)
    refused(change(api, resource, week=bad), 422, "invalid_hours")
    assert see(api, resource)["week"] == OFFICE


@pytest.mark.req("R-016", "R-095")
@pytest.mark.parametrize("bad", ["always", 7, [OFFICE], True], ids=["text", "a number", "a list", "true"])
def test_a_week_must_be_an_object_or_null(api, bad):
    refused(api.post("/resources", json={"name": unique("Weekly"), "week": bad}), 400, "invalid_request")
    resource = room(api, week=OFFICE)
    refused(change(api, resource, week=bad), 400, "invalid_request")
    assert see(api, resource)["week"] == OFFICE


@pytest.mark.req("R-016", "R-095")
def test_a_bad_week_has_its_place_among_the_reasons_for_refusal(api):
    taken = room(api)["name"]
    bad = week(mon={"opens": "18:00", "closes": "08:00"})
    refused(api.post("/resources", json={"name": " ", "week": bad, "daily_limit": 99}), 422, "invalid_name")
    refused(api.post("/resources", json={"name": taken, "week": bad, "daily_limit": 99}), 422, "invalid_hours")
    refused(api.post("/resources", json={"name": taken, "week": OFFICE, "daily_limit": 99}), 422, "invalid_limit")
    refused(api.post("/resources", json={"name": taken, "week": OFFICE}), 409, "name_taken")
    resource = room(api)
    assert ok(change(api, resource, week=OFFICE))["week"] == OFFICE
    refused(change(api, resource, week=bad, capacity=-1), 422, "invalid_hours")


@pytest.mark.req("R-022")
def test_a_booking_must_lie_within_the_hours_of_its_weekday(api):
    resource = room(api, week=OFFICE)
    assert ok(reserve(api, resource, on(0, 8), on(0, 9)), 201)["start"] == on(0, 8)
    assert ok(reserve(api, resource, on(0, 17), on(0, 18), user="ben"), 201)["end"] == on(0, 18)
    refused(reserve(api, resource, on(0, 7, 45), on(0, 8, 45)), 422, "outside_hours")
    refused(reserve(api, resource, on(4, 15, 30), on(4, 16, 30)), 422, "outside_hours")
    assert ok(reserve(api, resource, on(4, 15), on(4, 16)), 201)["end"] == on(4, 16)
    refused(reserve(api, resource, on(5, 9), on(5, 10)), 422, "outside_hours")
    refused(reserve(api, resource, on(5, 13), on(5, 14, 15)), 422, "outside_hours")
    assert ok(reserve(api, resource, on(5, 10), on(5, 14)), 201)["start"] == on(5, 10)
    refused(reserve(api, resource, on(6, 10), on(6, 11)), 422, "outside_hours")
    refused(reserve(api, resource, on(6, 0), on(6, 0, 15)), 422, "outside_hours")
    refused(reserve(api, resource, on(6, 12, week=2), on(6, 13, week=2)), 422, "outside_hours")
    assert ok(reserve(api, resource, on(5, 10, week=1), on(5, 11, week=1)), 201)["start"] == on(5, 10, week=1)
    assert len(held(api, resource)) == 5


@pytest.mark.req("R-022")
def test_while_a_resource_has_a_week_its_opens_and_closes_play_no_part(api):
    resource = room(api, opens="06:00", closes="22:00", week=OFFICE)
    refused(reserve(api, resource, on(0, 6), on(0, 7)), 422, "outside_hours")
    refused(reserve(api, resource, on(6, 12), on(6, 13)), 422, "outside_hours")
    ok(change(api, resource, week=None))
    assert ok(reserve(api, resource, on(0, 6), on(0, 7)), 201)["start"] == on(0, 6)
    assert ok(reserve(api, resource, on(6, 12), on(6, 13)), 201)["start"] == on(6, 12)
    refused(reserve(api, resource, on(0, 5), on(0, 6)), 422, "outside_hours")
    always = room(api, week=week(sun=None))
    refused(reserve(api, always, on(6, 12), on(6, 13)), 422, "outside_hours")
    refused(reserve(api, always, on(5, 7), on(5, 8)), 422, "outside_hours")


@pytest.mark.req("R-022")
def test_a_day_can_be_open_from_midnight_to_midnight(api):
    resource = room(api, week=week(sat={"opens": "00:00", "closes": "24:00"}, sun={"opens": "00:00", "closes": "24:00"}))
    assert ok(reserve(api, resource, on(5, 0), on(5, 1)), 201)["start"] == on(5, 0)
    assert ok(reserve(api, resource, on(5, 23), on(6, 0)), 201)["end"] == on(6, 0)
    refused(reserve(api, resource, on(5, 23, 30), on(6, 0, 30), user="ben"), 422, "outside_hours")
    refused(reserve(api, resource, on(4, 17, 30), on(4, 18, 30), user="ben"), 422, "outside_hours")
    assert ok(reserve(api, resource, on(6, 0), on(6, 1), user="ben"), 201)["start"] == on(6, 0)


@pytest.mark.req("R-022")
def test_a_change_cannot_take_a_booking_outside_the_hours_of_its_weekday(api):
    resource = room(api, week=OFFICE)
    booking = whole(ok(reserve(api, resource, on(0, 9), on(0, 10)), 201))
    refused(alter(api, booking, start=on(6, 9), end=on(6, 10)), 422, "outside_hours")
    refused(alter(api, booking, start=on(5, 9), end=on(5, 10)), 422, "outside_hours")
    refused(alter(api, booking, end=on(0, 18, 15), start=on(0, 17)), 422, "outside_hours")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, start=on(5, 10), end=on(5, 11)))["start"] == on(5, 10)


@pytest.mark.req("R-022", "R-038")
def test_availability_follows_the_week(api):
    resource = room(api, week=OFFICE)
    assert api.free(resource, on(4, 12), on(0, 12, week=1)) == spans(
        (on(4, 12), on(4, 16)), (on(5, 10), on(5, 14)), (on(0, 8, week=1), on(0, 12, week=1)))
    assert api.free(resource, on(6, 0), on(0, 0, week=1)) == []


@pytest.mark.req("R-022", "R-039")
def test_the_next_free_slot_follows_the_week(api):
    resource = room(api, week=OFFICE)
    assert next_free(api, resource, on(4, 15, 15), 60) == {"start": on(5, 10), "end": on(5, 11)}
    assert next_free(api, resource, on(5, 13, 15), 60) == {"start": on(0, 8, week=1), "end": on(0, 9, week=1)}
    assert next_free(api, resource, on(5, 10), 300) == {"start": on(0, 8, week=1), "end": on(0, 13, week=1)}
    assert next_free(api, room(api, week={day: None for day in OFFICE}), on(0, 0), 15) is None


@pytest.mark.req("R-022", "R-041", "R-061")
def test_free_resources_and_group_bookings_follow_the_week(api):
    group = label("wing")
    weekly, plain = family(api, 2, group=group)
    ok(change(api, weekly, week=OFFICE))
    assert free_in(api, on(6, 10), on(6, 11), group=group) == ids([plain])
    assert free_in(api, on(0, 10), on(0, 11), group=group) == ids([weekly, plain])
    assert ok(reserve_in(api, group, on(6, 10), on(6, 11)), 201)["resource_id"] == plain["id"]
    assert ok(reserve_in(api, group, on(0, 10), on(0, 11)), 201)["resource_id"] == weekly["id"]
    refused(reserve_in(api, group, on(6, 10), on(6, 11), user="ben"), 409, "none_free")


@pytest.mark.req("R-022", "R-030", "R-085")
def test_a_series_and_its_extensions_must_fit_the_week(api):
    resource = room(api, week=OFFICE)
    refused(repeat(api, resource, start=on(4, 9), end=on(4, 10), count=2), 422, "outside_hours")
    refused(repeat(api, resource, start=on(5, 10), end=on(5, 11), count=2), 422, "outside_hours")
    assert held(api, resource) == []
    weekly = ok(repeat(api, resource, start=on(4, 9), end=on(4, 10), repeat="weekly", count=3), 201)
    assert weekly["count"] == 3
    series = ok(repeat(api, resource, start=on(3, 10), end=on(3, 11), count=2), 201)
    assert ok(extend(api, series, 1))["bookings"][2]["start"] == on(5, 10)
    refused(extend(api, series, 1), 422, "outside_hours")
    assert ok(api.get(f"/series/{series['id']}"))["count"] == 3


@pytest.mark.req("R-022", "R-076")
def test_a_move_must_fit_the_week_of_the_new_resource(api):
    plain, weekly = room(api), room(api, week=OFFICE)
    sunday = whole(ok(reserve(api, plain, on(6, 10), on(6, 11)), 201))
    monday = ok(reserve(api, plain, on(0, 10), on(0, 11)), 201)
    refused(relocate(api, sunday, weekly), 422, "outside_hours")
    assert fetch(api, sunday) == sunday
    assert ok(relocate(api, monday, weekly))["resource_id"] == weekly["id"]


@pytest.mark.req("R-022", "R-071")
def test_the_waiting_list_follows_the_week(api):
    resource = room(api)
    booking = ok(reserve(api, resource, on(6, 10), on(6, 11), user="ana"), 201)
    other = ok(reserve(api, resource, on(0, 10), on(0, 11), user="ben"), 201)
    wanted = ok(queue(api, resource, on(6, 10), on(6, 11), user="zoe"), 201)
    ok(change(api, resource, week=OFFICE))
    ok(call_off(api, booking))
    assert entry(api, wanted) == entry_view(wanted)
    ok(change(api, resource, week=week()))
    ok(call_off(api, other, user="ben"))
    assert entry(api, wanted)["status"] == "fulfilled"


@pytest.mark.req("R-022", "R-090")
def test_the_days_of_a_resource_follow_the_week(api):
    resource = room(api, week=OFFICE, opens="06:00", closes="22:00")
    ok(reserve(api, resource, on(5, 10), on(5, 11)), 201)
    assert days(api, resource, date_on(4), date_on(0, week=1)) == [
        {"date": date_on(4), "open_minutes": 480, "booked_minutes": 0, "bookings": 0, "free_minutes": 480},
        {"date": date_on(5), "open_minutes": 240, "booked_minutes": 60, "bookings": 1, "free_minutes": 180},
        {"date": date_on(6), "open_minutes": 0, "booked_minutes": 0, "bookings": 0, "free_minutes": 0},
        {"date": date_on(0, week=1), "open_minutes": 600, "booked_minutes": 0, "bookings": 0, "free_minutes": 600}]


@pytest.mark.req("R-096")
def test_replacing_the_week_leaves_bookings_as_they_are(api):
    resource = room(api)
    early = whole(ok(reserve(api, resource, on(0, 6), on(0, 7), user="ben"), 201))
    sunday = whole(ok(reserve(api, resource, on(6, 10), on(6, 11)), 201))
    ok(change(api, resource, week=OFFICE))
    assert held(api, resource) == [early, sunday]
    assert ok(alter(api, sunday, title="Kept"))["title"] == "Kept"
    ok(change(api, resource, week={day: None for day in OFFICE}))
    assert [found["id"] for found in held(api, resource)] == [early["id"], sunday["id"]]
    assert ok(call_off(api, early, user="ben"))["status"] == "cancelled"


@pytest.mark.req("R-089")
def test_a_new_week_is_in_the_history_of_the_resource(api):
    resource = room(api)
    ok(change(api, resource, user="ana", week=OFFICE))
    ok(change(api, resource, user="ana", week=OFFICE))
    ok(change(api, resource, week=None))
    assert [(found["action"], found["by"], found["changes"]) for found in log(api, resource)] == [
        ("created", None, {}), ("changed", "ana", {"week": {"from": None, "to": OFFICE}}), ("changed", None, {"week": {"from": OFFICE, "to": None}})]


@pytest.mark.req("R-045")
def test_only_a_manager_can_replace_the_week_of_a_resource_that_has_managers(api):
    resource = room(api, managers=["mia"])
    refused(change(api, resource, week=OFFICE), 401, "user_required")
    refused(change(api, resource, user="ana", week=OFFICE), 403, "forbidden")
    assert see(api, resource)["week"] is None
    assert ok(change(api, resource, user="mia", week=OFFICE))["week"] == OFFICE


@pytest.mark.req("R-094")
def test_store_a_week_before_the_restart(api, state):
    state["week restart"] = room(api, week=OFFICE)


@pytest.mark.req("R-094")
@after_restart
def test_a_week_is_as_it_was(api, state):
    resource = state["week restart"]
    assert see(api, resource)["week"] == OFFICE
    refused(reserve(api, resource, on(6, 10), on(6, 11)), 422, "outside_hours")
    assert ok(reserve(api, resource, on(5, 10), on(5, 11)), 201)["status"] == "active"


@pytest.mark.req("R-097")
@pytest.mark.phase("before_upgrade")
def test_store_data_of_this_rung_before_the_week_arrives(api, state):
    stored = store(api)
    stored["timed"] = room(api, "Kept Timed", opens="08:00", closes="18:00", managers=["mia"])
    state["large week upgrade"] = stored


@pytest.mark.req("R-097")
@after_upgrade
def test_settings_and_resource_histories_are_unchanged_by_the_week_upgrade(api, state):
    stored = state["large week upgrade"]
    settings_and_histories_are_as_they_were(api, stored)
    timed = see(api, stored["timed"])
    assert [see(api, stored[name])["week"] for name in ("fitted", "plain", "timed")] == [None, None, None]
    assert settings(timed) == settings(stored["timed"]) and timed["managers"] == ["mia"]
    refused(reserve(api, stored["timed"], on(6, 7), on(6, 8)), 422, "outside_hours")
    assert ok(reserve(api, stored["timed"], on(6, 8), on(6, 9)), 201)["status"] == "active"


@pytest.mark.req("R-097")
@after_upgrade
def test_closures_and_waiting_entries_are_unchanged_by_the_week_upgrade(api, state):
    closures_are_as_they_were(api, state["large week upgrade"])
    waiting_entries_are_as_they_were(api, state["large week upgrade"])


@pytest.mark.req("R-097")
@after_upgrade
def test_bookings_versions_and_series_are_unchanged_by_the_week_upgrade(api, state):
    bookings_and_versions_are_as_they_were(api, state["large week upgrade"])
    series_are_as_they_were(api, state["large week upgrade"])


@pytest.mark.req("R-097")
@after_upgrade
def test_the_rules_and_the_waiting_list_still_work_after_the_week_upgrade(api, state):
    rules_still_hold(api, state["large week upgrade"])
    the_waiting_list_still_moves(api, state["large week upgrade"])
