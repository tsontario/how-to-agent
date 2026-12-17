"""R-084 to R-087: a Series as a whole."""

import pytest

from helpers import at, ok, refused
from large import alter, call_off, close, extend, from_now, held, no_overlaps, on, reserve, retitle, whole
from medium import change, history, repeat, retire, room, series_view, someone, together


def see_series(api, series):
    return ok(api.get(f"/series/{series['id']}"))


def titles(series):
    return [booking["title"] for booking in series["bookings"]]


@pytest.mark.req("R-084")
def test_a_series_has_the_title_it_was_created_with(api):
    series = ok(repeat(api, room(api), title="  Stand-up  ", count=2), 201)
    assert series["title"] == "Stand-up"
    ok(alter(api, series["bookings"][0], title="Kick-off"))
    after = see_series(api, series)
    assert after["title"] == "Stand-up" and titles(after) == ["Kick-off", "Stand-up"]


@pytest.mark.req("R-084")
def test_a_series_can_be_given_a_new_title(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=4), 201)
    ok(call_off(api, series["bookings"][1]))
    ok(alter(api, series["bookings"][2], title="Daily sync"))
    after = ok(retitle(api, series, "  Daily sync  "))
    assert after["title"] == "Daily sync"
    assert titles(after) == ["Daily sync", "Stand-up", "Daily sync", "Daily sync"]
    assert series_view(after) == series_view(see_series(api, series)) and see_series(api, series)["title"] == "Daily sync"
    first, cancelled, already, last = series["bookings"]
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in history(api, first)] == [
        ("created", "ana", {}), ("changed", "ana", {"title": {"from": "Stand-up", "to": "Daily sync"}})]
    assert [entry["action"] for entry in history(api, cancelled)] == ["created", "cancelled"]
    assert [entry["action"] for entry in history(api, already)] == ["created", "changed"]
    assert [entry["action"] for entry in history(api, last)] == ["created", "changed"]
    ok(retitle(api, series, "Daily sync"))
    assert [entry["action"] for entry in history(api, first)] == ["created", "changed"]


@pytest.mark.req("R-084")
def test_only_the_user_of_a_series_can_give_it_a_good_title(api):
    series = ok(repeat(api, room(api), count=2), 201)
    path = f"/series/{series['id']}"
    refused(api.patch(path, json={"title": "Daily sync"}), 401, "user_required")
    refused(api.patch("/series/no-such-series", user="ana", json={"title": "Daily sync"}), 404, "not_found")
    refused(api.patch(path, user="ana", json={}), 400, "invalid_request")
    refused(api.patch(path, user="ana", json={"title": 5}), 400, "invalid_request")
    refused(retitle(api, series, "Daily sync", user="ben"), 403, "forbidden")
    refused(retitle(api, series, "", user="ben"), 403, "forbidden")
    refused(retitle(api, series, "   "), 422, "invalid_title")
    refused(retitle(api, series, "t" * 201), 422, "invalid_title")
    after = see_series(api, series)
    assert after["title"] == "Stand-up" and titles(after) == ["Stand-up"] * 2
    assert ok(retitle(api, series, "t" * 200))["title"] == "t" * 200


@pytest.mark.req("R-028", "R-084")
def test_a_series_on_a_retired_resource_can_still_be_given_a_new_title(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=2), 201)
    ok(retire(api, resource))
    assert titles(ok(retitle(api, series, "Farewell"))) == ["Farewell"] * 2


@pytest.mark.req("R-085")
def test_a_series_can_be_extended(api):
    resource = room(api)
    series = ok(repeat(api, resource, repeat="weekly", count=2), 201)
    after = ok(extend(api, series, 2))
    assert after["count"] == 4 and len(after["bookings"]) == 4
    assert series_view(after)["bookings"][:2] == series_view(series)["bookings"]
    for n, booking in enumerate(after["bookings"]):
        assert whole(booking) == {"id": booking["id"], "resource_id": resource["id"], "user_id": "ana", "title": "Stand-up",
                                  "start": at(9, day=7 * n), "end": at(10, day=7 * n), "status": "active", "series_id": series["id"],
                                  "party_size": 1, "notes": ""}
    assert len({booking["id"] for booking in after["bookings"]}) == 4
    assert series_view(see_series(api, series)) == series_view(after)
    assert [(entry["action"], entry["by"]) for entry in history(api, after["bookings"][3])] == [("created", "ana")]
    assert held(api, resource) == [whole(booking) for booking in after["bookings"]]
    assert ok(extend(api, series, 1))["count"] == 5


@pytest.mark.req("R-085")
def test_an_extension_follows_the_places_the_series_was_given(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=3), 201)
    ok(alter(api, series["bookings"][2], start=at(15, day=5), end=at(17, day=5)))
    ok(call_off(api, series["bookings"][1]))
    ok(retitle(api, series, "Daily sync"))
    ok(alter(api, series["bookings"][0], title="Kick-off"))
    after = ok(extend(api, series, 2))
    assert [(booking["start"], booking["end"]) for booking in after["bookings"]] == [
        (at(9), at(10)), (at(9, day=1), at(10, day=1)), (at(15, day=5), at(17, day=5)), (at(9, day=3), at(10, day=3)), (at(9, day=4), at(10, day=4))]
    assert titles(after) == ["Kick-off", "Stand-up", "Daily sync", "Daily sync", "Daily sync"]
    assert [booking["status"] for booking in after["bookings"]] == ["active", "cancelled", "active", "active", "active"]
    assert after["count"] == 5 and after["title"] == "Daily sync"


@pytest.mark.req("R-085")
def test_a_bad_count_of_further_bookings_is_refused(api):
    resource = room(api)
    series = ok(repeat(api, resource, repeat="weekly", count=2), 201)
    for count in (0, -1, 1.5, 29):
        refused(extend(api, series, count), 422, "invalid_repeat")
    assert see_series(api, series)["count"] == 2 and len(held(api, resource, end=at(0, day=300))) == 2
    long = ok(repeat(api, room(api), count=28), 201)
    refused(extend(api, long, 3), 422, "invalid_repeat")
    assert ok(extend(api, long, 2))["count"] == 30
    refused(extend(api, long, 1), 422, "invalid_repeat")


@pytest.mark.req("R-085")
def test_only_the_user_of_a_series_can_extend_it(api):
    series = ok(repeat(api, room(api), count=2), 201)
    path = f"/series/{series['id']}/extend"
    refused(api.post(path, json={"count": 1}), 401, "user_required")
    refused(api.post("/series/no-such-series/extend", user="ana", json={"count": 1}), 404, "not_found")
    refused(api.post(path, user="ana", json={}), 400, "invalid_request")
    refused(api.post(path, user="ana", json={"count": "1"}), 400, "invalid_request")
    refused(extend(api, series, 1, user="ben"), 403, "forbidden")
    refused(extend(api, series, 0, user="ben"), 403, "forbidden")
    assert see_series(api, series)["count"] == 2


@pytest.mark.req("R-086")
def test_an_extension_is_made_whole_or_not_at_all(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=2), 201)
    other = whole(ok(reserve(api, resource, at(9, 30, day=3), at(10, 30, day=3), user="ben"), 201))
    refused(extend(api, series, 3), 409, "conflict")
    after = see_series(api, series)
    assert after["count"] == 2 and series_view(after) == series_view(series)
    assert held(api, resource) == [whole(booking) for booking in series["bookings"]] + [other]
    assert ok(extend(api, series, 1))["count"] == 3
    refused(extend(api, series, 1), 409, "conflict")


@pytest.mark.req("R-086")
def test_a_series_on_a_retired_resource_cannot_be_extended(api):
    resource = room(api)
    series = ok(repeat(api, resource, count=2), 201)
    ok(retire(api, resource))
    refused(extend(api, series, 1), 409, "resource_retired")
    refused(extend(api, series, 99), 409, "resource_retired")
    assert see_series(api, series)["count"] == 2


@pytest.mark.req("R-086")
def test_an_extension_is_never_left_partly_made(api):
    for _ in range(3):
        resource = room(api)
        series = ok(repeat(api, resource, count=2), 201)
        calls = [lambda: extend(api, series, 5)]
        calls += [lambda day=day: reserve(api, resource, at(9, 30, day=day), at(10, 30, day=day), user=someone()) for day in range(2, 7)]
        extension, *others = together(calls)
        after = see_series(api, series)
        now = held(api, resource)
        assert no_overlaps(now) and len(after["bookings"]) == after["count"]
        if extension.status_code == 200:
            assert after["count"] == 7 and len(now) == 7
            for response in others:
                refused(response, 409, "conflict")
        else:
            refused(extension, 409, "conflict")
            assert after["count"] == 2 and len(now) == 2 + sum(response.status_code == 201 for response in others)


@pytest.mark.req("R-087")
def test_every_booking_of_a_series_must_pass_the_booking_rules(api):
    soon = from_now()
    refused(repeat(api, room(api, min_minutes=120)), 422, "too_short")
    refused(repeat(api, room(api, max_minutes=30)), 422, "too_long")
    far = room(api, max_days_ahead=31)
    refused(repeat(api, far, count=5), 422, "too_far_ahead")
    assert held(api, far) == []
    early = room(api, min_notice_minutes=120)
    refused(repeat(api, early, start=soon(60), end=soon(120)), 422, "too_soon")
    assert held(api, early, soon(0), at(0, day=40)) == []
    assert ok(repeat(api, room(api, min_minutes=60, max_minutes=60, min_notice_minutes=120, max_days_ahead=40), count=3), 201)["count"] == 3


@pytest.mark.req("R-087")
def test_no_booking_of_a_series_can_overlap_a_closure(api):
    resource = room(api)
    ok(close(api, resource, at(9, 30, day=2), at(12, day=2)), 201)
    refused(repeat(api, resource, count=4), 422, "closed")
    assert held(api, resource) == []
    assert ok(repeat(api, resource, count=2), 201)["count"] == 2
    assert ok(repeat(api, resource, start=at(12), end=at(13), count=4), 201)["count"] == 4


@pytest.mark.req("R-087")
def test_a_series_cannot_take_its_user_past_the_weekly_limit(api):
    resource = room(api, weekly_limit=2)
    refused(repeat(api, resource, start=on(0, 9), end=on(0, 10), count=3), 409, "limit_reached")
    assert held(api, resource) == []
    assert ok(repeat(api, resource, start=on(0, 13), end=on(0, 14), repeat="weekly", count=3, user="ben"), 201)["count"] == 3
    ok(reserve(api, resource, on(4, 9), on(4, 10)), 201)
    refused(repeat(api, resource, start=on(0, 9), end=on(0, 10), count=2), 409, "limit_reached")
    assert ok(repeat(api, resource, start=on(6, 9), end=on(6, 10), count=3), 201)["count"] == 3
    assert len(held(api, resource)) == 7


@pytest.mark.req("R-087")
def test_every_booking_of_an_extension_must_pass_the_booking_rules(api):
    resource = room(api)
    series = ok(repeat(api, resource, start=on(0, 9), end=on(0, 10), count=2), 201)
    ok(close(api, resource, on(3, 8), on(3, 12)), 201)
    refused(extend(api, series, 2), 422, "closed")
    ok(change(api, resource, weekly_limit=3))
    assert ok(extend(api, series, 1))["count"] == 3
    refused(extend(api, series, 1), 422, "closed")
    limited = room(api, weekly_limit=3)
    other = ok(repeat(api, limited, start=on(0, 9), end=on(0, 10), count=2), 201)
    refused(extend(api, other, 2), 409, "limit_reached")
    assert ok(extend(api, other, 1))["count"] == 3
    ok(change(api, limited, weekly_limit=0, max_minutes=30))
    refused(extend(api, other, 1), 422, "too_long")
    assert see_series(api, other)["count"] == 3 and len(held(api, limited)) == 3
