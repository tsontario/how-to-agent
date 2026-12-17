"""R-088 to R-092: still more ways to read."""

import re

import pytest

from helpers import at, ok, refused, unique
from large import CSV_HEADER, as_csv, call_off, close, date, days, held, log, reserve, rows_of, user_usage, whole
from medium import change, of_user, retire, room, someone

AN_INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


@pytest.mark.req("R-088")
def test_the_bookings_of_a_resource_can_be_narrowed_to_one_user(api):
    resource, user = room(api), someone()
    first = whole(ok(reserve(api, resource, at(9), at(10), user=user), 201))
    ok(reserve(api, resource, at(10), at(11), user="ben"), 201)
    third = whole(ok(call_off(api, ok(reserve(api, resource, at(11), at(12), user=user), 201), user=user)))
    assert held(api, resource, user_id=user) == [first]
    assert held(api, resource, user_id=user, include_cancelled="true") == [first, third]
    assert held(api, resource, at(10), at(12), user_id=user) == []
    assert held(api, resource, user_id=someone()) == []
    assert len(held(api, resource)) == 2


@pytest.mark.req("R-088")
def test_the_bookings_of_a_user_can_be_narrowed_to_one_resource(api):
    here, there, user = room(api), room(api), someone()
    first = ok(reserve(api, here, at(9), at(10), user=user), 201)
    second = ok(reserve(api, there, at(9), at(10), user=user), 201)
    third = ok(call_off(api, ok(reserve(api, there, at(11), at(12), user=user), 201), user=user))
    assert [found["id"] for found in of_user(api, user, resource_id=here["id"])] == [first["id"]]
    assert [found["id"] for found in of_user(api, user, resource_id=there["id"])] == [second["id"]]
    assert [found["id"] for found in of_user(api, user, resource_id=there["id"], include_cancelled="true")] == [second["id"], third["id"]]
    assert of_user(api, user, resource_id="no-such-resource") == []
    assert of_user(api, user, resource_id=room(api)["id"]) == []
    assert len(of_user(api, user)) == 2


@pytest.mark.req("R-089")
def test_a_resource_has_a_history(api):
    resource = ok(api.post("/resources", user="ana", json={"name": unique("Room"), "capacity": 4}), 201)
    ok(change(api, resource, user="ben", capacity=6, opens="08:00", closes="18:00"))
    ok(change(api, resource, user="ben", capacity=6, opens="08:00"))
    ok(change(api, resource, features=["phone", "tv"], group="floor-2", capacity=6))
    refused(change(api, resource, user="cho", capacity=-1), 422, "invalid_setting")
    ok(retire(api, resource, user="cho"))
    refused(retire(api, resource, user="cho"), 409, "resource_retired")
    entries = log(api, resource)
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in entries] == [
        ("created", "ana", {}),
        ("changed", "ben", {"capacity": {"from": 4, "to": 6}, "opens": {"from": None, "to": "08:00"}, "closes": {"from": None, "to": "18:00"}}),
        ("changed", None, {"features": {"from": [], "to": ["phone", "tv"]}, "group": {"from": None, "to": "floor-2"}}),
        ("retired", "cho", {})]
    assert all(AN_INSTANT.match(entry["at"]) for entry in entries)
    assert [entry["at"] for entry in entries] == sorted(entry["at"] for entry in entries)


@pytest.mark.req("R-089")
def test_the_history_of_a_resource_names_every_setting_that_changed(api):
    resource = room(api)
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in log(api, resource)] == [("created", None, {})]
    ok(change(api, resource, daily_limit=2, min_minutes=30, max_minutes=120, min_notice_minutes=60, max_days_ahead=90, weekly_limit=5))
    assert log(api, resource)[-1]["changes"] == {
        "daily_limit": {"from": 0, "to": 2}, "min_minutes": {"from": 15, "to": 30}, "max_minutes": {"from": 480, "to": 120},
        "min_notice_minutes": {"from": 0, "to": 60}, "max_days_ahead": {"from": 0, "to": 90}, "weekly_limit": {"from": 0, "to": 5}}
    ok(reserve(api, resource, at(9), at(10)), 201)
    assert len(log(api, resource)) == 2
    refused(api.get("/resources/no-such-resource/history"), 404, "not_found")


@pytest.mark.req("R-090")
def test_a_resource_can_be_summarised_day_by_day(api):
    resource = room(api, opens="08:00", closes="18:00")
    ok(reserve(api, resource, at(9), at(10, 30)), 201)
    ok(reserve(api, resource, at(14), at(15), user="ben"), 201)
    ok(call_off(api, ok(reserve(api, resource, at(11), at(12)), 201)))
    ok(reserve(api, resource, at(9, day=2), at(10, day=2)), 201)
    ok(close(api, resource, at(16), at(19)), 201)
    assert days(api, resource, date(0), date(2)) == [
        {"date": date(0), "open_minutes": 600, "booked_minutes": 150, "bookings": 2, "free_minutes": 330},
        {"date": date(1), "open_minutes": 600, "booked_minutes": 0, "bookings": 0, "free_minutes": 600},
        {"date": date(2), "open_minutes": 600, "booked_minutes": 60, "bookings": 1, "free_minutes": 540}]
    assert days(api, resource, date(1), date(1)) == [
        {"date": date(1), "open_minutes": 600, "booked_minutes": 0, "bookings": 0, "free_minutes": 600}]
    assert [day["date"] for day in days(api, resource, date(-3), date(27))] == [date(n) for n in range(-3, 28)]


@pytest.mark.req("R-090")
def test_a_day_of_a_resource_that_is_always_open_has_1440_open_minutes(api):
    resource = room(api)
    ok(reserve(api, resource, at(23), at(1, day=1)), 201)
    assert days(api, resource, date(0), date(1)) == [
        {"date": date(0), "open_minutes": 1440, "booked_minutes": 60, "bookings": 1, "free_minutes": 1380},
        {"date": date(1), "open_minutes": 1440, "booked_minutes": 60, "bookings": 1, "free_minutes": 1380}]
    whole_day = room(api, opens="00:00", closes="24:00")
    assert days(api, whole_day, date(0), date(0))[0]["open_minutes"] == 1440
    ok(retire(api, resource))
    assert days(api, resource, date(0), date(0)) == [
        {"date": date(0), "open_minutes": 1440, "booked_minutes": 60, "bookings": 1, "free_minutes": 0}]


@pytest.mark.req("R-016", "R-090")
def test_a_bad_request_for_days_is_refused(api):
    resource = room(api)
    path = f"/resources/{resource['id']}/days"
    refused(api.get("/resources/no-such-resource/days", params={"from": "x", "to": "y"}), 404, "not_found")
    refused(api.get(path, params={"from": date(0)}), 400, "invalid_request")
    for bad in ("tomorrow", at(0), date(0).replace("-", "/"), date(0)[2:], "2027-02-30", "2027-13-01"):
        refused(api.get(path, params={"from": bad, "to": date(40)}), 422, "invalid_date")
        refused(api.get(path, params={"from": date(0), "to": bad}), 422, "invalid_date")
    refused(api.get(path, params={"from": date(1), "to": date(0)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": date(0), "to": date(31)}), 422, "invalid_interval")
    assert len(ok(api.get(path, params={"from": date(0), "to": date(30)}))) == 31


@pytest.mark.req("R-091")
def test_the_usage_of_a_user_is_counted_across_resources(api):
    here, there, user = room(api), room(api), someone()
    ok(reserve(api, here, at(9), at(10), user=user), 201)
    ok(reserve(api, here, at(11), at(12, 30), user=user), 201)
    ok(reserve(api, there, at(9), at(9, 30), user=user), 201)
    ok(call_off(api, ok(reserve(api, there, at(14), at(15), user=user), 201), user=user))
    ok(reserve(api, here, at(13), at(14), user="ben"), 201)
    counted = user_usage(api, user, at(0), at(0, day=1))
    assert (counted["booked_minutes"], counted["bookings"]) == (180, 3)
    assert counted["by_resource"] == {here["id"]: {"booked_minutes": 150, "bookings": 2}, there["id"]: {"booked_minutes": 30, "bookings": 1}}
    clipped = user_usage(api, user, at(9, 30), at(11, 30))
    assert (clipped["booked_minutes"], clipped["bookings"]) == (60, 2)
    assert clipped["by_resource"] == {here["id"]: {"booked_minutes": 60, "bookings": 2}}
    nobody = user_usage(api, someone(), at(0), at(0, day=31))
    assert (nobody["booked_minutes"], nobody["bookings"], nobody["by_resource"]) == (0, 0, {})


@pytest.mark.req("R-016", "R-091")
def test_a_bad_window_for_the_usage_of_a_user_is_refused(api):
    path = f"/users/{someone()}/usage"
    refused(api.get(path, params={"from": at(0)}), 400, "invalid_request")
    refused(api.get(path, params={"from": "noon", "to": at(1)}), 422, "invalid_time")
    refused(api.get(path, params={"from": at(1), "to": at(1)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(0, 5), "to": at(1)}), 422, "invalid_interval")
    refused(api.get(path, params={"from": at(0), "to": at(0, 15, day=31)}), 422, "invalid_interval")


@pytest.mark.req("R-092")
def test_the_bookings_of_a_resource_can_be_fetched_as_csv(api):
    resource = room(api)
    awkward = 'Budget, "final"\nround two'
    first = ok(reserve(api, resource, at(9), at(10), title=awkward, party_size=4), 201)
    second = ok(reserve(api, resource, at(11), at(12), user="ben", title="Plain"), 201)
    third = ok(call_off(api, ok(reserve(api, resource, at(13), at(14)), 201)))
    response = as_csv(api, resource)
    assert response.content.decode("utf-8").splitlines()[0] == ",".join(CSV_HEADER)
    assert rows_of(response) == [
        CSV_HEADER, [first["id"], "ana", awkward, at(9), at(10), "active", "4"], [second["id"], "ben", "Plain", at(11), at(12), "active", "1"]]
    assert rows_of(as_csv(api, resource, include_cancelled="true"))[3] == [third["id"], "ana", "Planning", at(13), at(14), "cancelled", "1"]
    assert rows_of(as_csv(api, resource, at(10), at(11, 15))) == [CSV_HEADER, [second["id"], "ben", "Plain", at(11), at(12), "active", "1"]]
    assert rows_of(as_csv(api, resource, at(0, day=1), at(0, day=2))) == [CSV_HEADER]


@pytest.mark.req("R-016", "R-092")
def test_a_bad_request_for_csv_is_refused_as_any_other(api):
    resource = room(api)
    refused(api.get("/resources/no-such-resource/bookings.csv", params={"from": at(0), "to": at(1)}), 404, "not_found")
    refused(as_csv(api, resource, "noon", at(1)), 422, "invalid_time")
    refused(as_csv(api, resource, at(1), at(0)), 422, "invalid_interval")
    refused(as_csv(api, resource, include_cancelled="yes"), 400, "invalid_request")
    refused(api.get(f"/resources/{resource['id']}/bookings.csv", params={"from": at(0)}), 400, "invalid_request")
