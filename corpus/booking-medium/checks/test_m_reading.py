"""R-039 to R-042: the next free slot, a User's Bookings, free Resources and usage."""

from datetime import datetime, timedelta, timezone

import pytest

from helpers import FORMAT, at, ok, refused, slot_from_now
from medium import book, change, free_ids, full, next_free, of_user, repeat, retire, room, someone, usage


@pytest.mark.req("R-039")
def test_the_next_free_slot_of_an_empty_resource_starts_at_once(api):
    resource = room(api)
    assert next_free(api, resource, at(9), 60) == {"start": at(9), "end": at(10)}
    assert next_free(api, resource, at(9, 15), 15) == {"start": at(9, 15), "end": at(9, 30)}
    assert next_free(api, resource, at(20), 480) == {"start": at(20), "end": at(4, day=1)}


@pytest.mark.req("R-039")
def test_the_next_free_slot_starts_on_a_slot_boundary(api):
    resource = room(api)
    assert next_free(api, resource, at(9, 0, 1), 30) == {"start": at(9, 15), "end": at(9, 45)}
    assert next_free(api, resource, at(9, 14, 59), 30) == {"start": at(9, 15), "end": at(9, 45)}
    assert next_free(api, resource, at(23, 50), 30) == {"start": at(0, day=1), "end": at(0, 30, day=1)}


@pytest.mark.req("R-039")
def test_the_next_free_slot_skips_bookings(api):
    resource = room(api)
    ok(book(api, resource, at(9), at(10)), 201)
    ok(book(api, resource, at(10, 30), at(11)), 201)
    cancelled = ok(book(api, resource, at(11), at(12)), 201)
    ok(book(api, resource, at(12), at(13)), 201)
    assert next_free(api, resource, at(9), 30) == {"start": at(10), "end": at(10, 30)}
    assert next_free(api, resource, at(9), 45) == {"start": at(13), "end": at(13, 45)}
    assert next_free(api, resource, at(8), 60) == {"start": at(8), "end": at(9)}
    assert next_free(api, resource, at(8, 15), 60) == {"start": at(13), "end": at(14)}
    ok(api.post(f"/bookings/{cancelled['id']}/cancel", user="ana"))
    assert next_free(api, resource, at(9), 45) == {"start": at(11), "end": at(11, 45)}
    assert next_free(api, resource, at(9), 60) == {"start": at(11), "end": at(12)}
    assert next_free(api, resource, at(9), 75) == {"start": at(13), "end": at(14, 15)}


@pytest.mark.req("R-022", "R-039")
def test_the_next_free_slot_lies_within_the_hours(api):
    resource = room(api, opens="08:00", closes="18:00")
    assert next_free(api, resource, at(6), 60) == {"start": at(8), "end": at(9)}
    assert next_free(api, resource, at(17, 15), 60) == {"start": at(8, day=1), "end": at(9, day=1)}
    assert next_free(api, resource, at(17), 60) == {"start": at(17), "end": at(18)}
    ok(repeat(api, resource, start=at(8), end=at(16), count=2), 201)
    assert next_free(api, resource, at(0), 150) == {"start": at(8, day=2), "end": at(10, 30, day=2)}
    assert next_free(api, resource, at(0), 120) == {"start": at(16), "end": at(18)}


@pytest.mark.req("R-039")
def test_there_is_no_slot_when_none_can_fit_or_the_resource_is_retired(api):
    short = room(api, opens="08:00", closes="10:00")
    assert next_free(api, short, at(0), 120) == {"start": at(8), "end": at(10)}
    assert next_free(api, short, at(0), 135) is None
    resource = room(api)
    ok(retire(api, resource))
    assert next_free(api, resource, at(9), 15) is None


@pytest.mark.req("R-039")
def test_the_next_free_slot_is_never_in_the_past(api):
    resource = room(api)
    slot = next_free(api, resource, slot_from_now(-24 * 60), 30)
    start = datetime.strptime(slot["start"], FORMAT).replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    assert now - timedelta(seconds=5) <= start <= now + timedelta(minutes=15, seconds=5)
    assert start.minute % 15 == 0 and start.second == 0
    assert next_free(api, resource, slot_from_now(-40 * 24 * 60), 30) is None


@pytest.mark.req("R-016", "R-039")
def test_the_next_free_slot_needs_an_instant_and_a_length(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/next-free"
    refused(api.get(path, params={"after": "today", "minutes": 30}), 422, "invalid_time")
    refused(api.get(path, params={"after": at(9)[:-1], "minutes": 30}), 422, "invalid_time")
    for minutes in (0, 10, 20, 495, 500, 100000):
        refused(api.get(path, params={"after": at(9), "minutes": minutes}), 422, "invalid_interval")
    for minutes in ("half an hour", "30.0", "-30", ""):
        refused(api.get(path, params={"after": at(9), "minutes": minutes}), 400, "invalid_request")
    refused(api.get(path, params={"after": at(9)}), 400, "invalid_request")
    refused(api.get(path, params={"minutes": 30}), 400, "invalid_request")
    refused(api.get(path, params={"after": "today", "minutes": "soon"}), 400, "invalid_request")
    refused(api.get(path, params={"after": "today", "minutes": 20}), 422, "invalid_time")
    refused(api.get("/resources/no-such-resource/next-free", params={"after": at(9), "minutes": 30}), 404, "not_found")


@pytest.mark.req("R-040")
def test_a_users_bookings_are_listed_across_resources_in_order(api):
    first, second, user = room(api), room(api), someone()
    late = full(ok(book(api, first, at(15), at(16), user=user), 201))
    early = full(ok(book(api, second, at(9), at(10), user=user), 201))
    middle = full(ok(book(api, first, at(11), at(12), user=user), 201))
    ok(book(api, first, at(13), at(14), user=someone()), 201)
    assert of_user(api, user) == [early, middle, late]
    assert of_user(api, user, at(10), at(15)) == [middle]
    assert of_user(api, user, at(9, 30), at(15, 30)) == [early, middle, late]
    assert of_user(api, user, at(16), at(20)) == []


@pytest.mark.req("R-040")
def test_a_users_cancelled_bookings_are_listed_only_when_asked_for(api):
    resource, user = room(api), someone()
    kept = full(ok(book(api, resource, at(9), at(10), user=user), 201))
    dropped = ok(book(api, resource, at(11), at(12), user=user), 201)
    dropped = full(ok(api.post(f"/bookings/{dropped['id']}/cancel", user=user)))
    assert of_user(api, user) == [kept]
    assert of_user(api, user, include_cancelled="false") == [kept]
    assert of_user(api, user, include_cancelled="true") == [kept, dropped]


@pytest.mark.req("R-040")
def test_a_users_bookings_include_series_and_retired_resources(api):
    resource, user = room(api), someone()
    series = ok(repeat(api, resource, user=user, count=2), 201)
    ok(retire(api, resource))
    assert of_user(api, user) == [full(booking) for booking in series["bookings"]]
    same_start = full(ok(book(api, room(api), at(9), at(10), user=user), 201))
    found = of_user(api, user)
    assert [booking["start"] for booking in found] == [at(9), at(9), at(9, day=1)]
    assert same_start in found[:2]


@pytest.mark.req("R-016", "R-040")
def test_a_users_bookings_need_a_window(api):
    user = someone()
    path = f"/users/{user}/bookings"
    assert ok(api.get(path, params={"from": at(0), "to": at(1)})) == []
    refused(api.get(path, params={"from": at(0)}), 400, "invalid_request")
    refused(api.get(path, params={"from": at(0), "to": at(1), "include_cancelled": "maybe"}), 400, "invalid_request")
    refused(api.get(path, params={"from": "now", "to": at(1)}), 422, "invalid_time")
    refused(api.get(path, params={"from": at(1), "to": at(1)}), 422, "invalid_interval")


@pytest.mark.req("R-041")
def test_free_resources_are_those_that_could_take_the_booking(api):
    free, booked, touching, closed, gone = (room(api, label) for label in ("Free", "Booked", "Touching", "Closed", "Gone"))
    ok(book(api, booked, at(9, 30), at(10, 30)), 201)
    ok(book(api, touching, at(8), at(9)), 201)
    ok(book(api, touching, at(10), at(11)), 201)
    ok(change(api, closed, opens="12:00", closes="18:00"))
    ok(retire(api, gone))
    mine = [free["id"], booked["id"], touching["id"], closed["id"], gone["id"]]
    found = [resource_id for resource_id in free_ids(api, at(9), at(10)) if resource_id in mine]
    assert sorted(found) == sorted([free["id"], touching["id"]])
    found = [resource_id for resource_id in free_ids(api, at(12), at(13)) if resource_id in mine]
    assert sorted(found) == sorted([free["id"], booked["id"], touching["id"], closed["id"]])


@pytest.mark.req("R-003", "R-041")
def test_free_resources_come_in_the_order_of_the_list_with_all_their_fields(api):
    rooms = [room(api, label, daily_limit=limit) for label, limit in (("zebra", 1), ("Apple", 0), ("mango", 2))]
    answer = ok(api.get("/free-resources", params={"start": at(9), "end": at(10)}))
    names = [resource["name"] for resource in answer]
    assert names == sorted(names, key=str.lower)
    listed = {resource["id"]: resource for resource in ok(api.get("/resources"))}
    for resource in rooms:
        assert next(entry for entry in answer if entry["id"] == resource["id"]) == listed[resource["id"]]


@pytest.mark.req("R-041")
def test_free_resources_ignore_cancelled_bookings_and_the_daily_limit(api):
    resource = room(api, daily_limit=1)
    cancelled = ok(book(api, resource, at(9), at(10)), 201)
    ok(api.post(f"/bookings/{cancelled['id']}/cancel", user="ana"))
    ok(book(api, resource, at(14), at(15)), 201)
    assert resource["id"] in free_ids(api, at(9), at(10))
    assert resource["id"] not in free_ids(api, at(14, 45), at(15, 45))


@pytest.mark.req("R-016", "R-041")
def test_free_resources_need_an_interval_that_a_booking_could_have(api):
    def ask(**params):
        return api.get("/free-resources", params=params)

    refused(ask(start=at(9)), 400, "invalid_request")
    refused(ask(end=at(10)), 400, "invalid_request")
    refused(ask(start="morning", end=at(10)), 422, "invalid_time")
    refused(ask(start=at(9), end=at(9)), 422, "invalid_interval")
    refused(ask(start=at(10), end=at(9)), 422, "invalid_interval")
    refused(ask(start=at(9, 5), end=at(10)), 422, "invalid_interval")
    refused(ask(start=at(9), end=at(17, 15)), 422, "invalid_interval")
    assert ask(start=at(9), end=at(17)).status_code == 200
    assert ask(start=at(9, day=-60), end=at(10, day=-60)).status_code == 200


@pytest.mark.req("R-042")
def test_usage_counts_the_booked_minutes_within_the_window(api):
    resource, ana, ben = room(api), someone("ana"), someone("ben")
    ok(book(api, resource, at(9), at(10), user=ana), 201)
    ok(book(api, resource, at(11), at(12, 30), user=ben), 201)
    ok(book(api, resource, at(14), at(14, 15), user=ana), 201)
    dropped = ok(book(api, resource, at(16), at(17), user=ana), 201)
    ok(api.post(f"/bookings/{dropped['id']}/cancel", user=ana))
    assert usage(api, resource, at(0), at(0, day=1)) == {
        "booked_minutes": 165, "bookings": 3,
        "by_user": {ana: {"booked_minutes": 75, "bookings": 2}, ben: {"booked_minutes": 90, "bookings": 1}}}


@pytest.mark.req("R-042")
def test_usage_counts_only_the_part_of_a_booking_inside_the_window(api):
    resource, ana, ben = room(api), someone("ana"), someone("ben")
    ok(book(api, resource, at(9), at(11), user=ana), 201)
    ok(book(api, resource, at(11), at(13), user=ben), 201)
    ok(book(api, resource, at(22), at(2, day=1), user=ana), 201)
    assert usage(api, resource, at(10), at(12)) == {
        "booked_minutes": 120, "bookings": 2,
        "by_user": {ana: {"booked_minutes": 60, "bookings": 1}, ben: {"booked_minutes": 60, "bookings": 1}}}
    assert usage(api, resource, at(10, 45), at(11, 15))["booked_minutes"] == 30
    assert usage(api, resource, at(0, day=1), at(0, day=2)) == {
        "booked_minutes": 120, "bookings": 1, "by_user": {ana: {"booked_minutes": 120, "bookings": 1}}}
    assert usage(api, resource, at(13), at(22)) == {"booked_minutes": 0, "bookings": 0, "by_user": {}}


@pytest.mark.req("R-042")
def test_usage_covers_series_and_retired_resources(api):
    resource, user = room(api), someone()
    ok(repeat(api, resource, user=user, start=at(9), end=at(10, 30), count=5), 201)
    ok(retire(api, resource))
    assert usage(api, resource, at(0), at(0, day=31)) == {
        "booked_minutes": 450, "bookings": 5, "by_user": {user: {"booked_minutes": 450, "bookings": 5}}}


@pytest.mark.req("R-016", "R-042")
def test_usage_needs_a_window_of_at_most_31_days(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/usage"
    assert api.get(path, params={"from": at(0), "to": at(0, day=31)}).status_code == 200
    refused(api.get(path, params={"from": at(0), "to": at(0, 0, 1, day=31)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(1), "to": at(0)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(0, 0, 30), "to": at(1)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(0), "to": at(1, 5)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(0), "to": "later"}), 422, "invalid_time")
    refused(api.get(path, params={"to": at(1)}), 400, "invalid_request")
    refused(api.get("/resources/no-such-resource/usage", params={"from": at(0), "to": at(1)}), 404, "not_found")
