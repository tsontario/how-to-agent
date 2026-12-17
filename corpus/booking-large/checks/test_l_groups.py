"""R-061 and R-062: a Booking on any Resource of a group."""

import pytest

from helpers import ID, at, ok, refused, unique
from large import close, family, fetch, held, ids, label, reserve, reserve_in, whole
from medium import change, history, retire, room, someone, together

pytestmark = pytest.mark.req("R-061")


def test_a_group_booking_goes_to_the_first_resource_in_name_order(api):
    group = label("pool")
    first, second, third = family(api, 3, group=group)
    one = ok(reserve_in(api, group, at(9), at(10), user="ana", title="  Pooled  ", party_size=3, notes="any room"), 201)
    assert ID.match(one["id"])
    assert whole(one) == {"id": one["id"], "resource_id": first["id"], "user_id": "ana", "title": "Pooled", "start": at(9), "end": at(10),
                          "status": "active", "series_id": None, "party_size": 3, "notes": "any room"}
    assert fetch(api, one) == whole(one)
    assert held(api, first) == [whole(one)]
    assert [(entry["action"], entry["by"]) for entry in history(api, one)] == [("created", "ana")]
    assert ok(reserve_in(api, group, at(9), at(10), user="ben"), 201)["resource_id"] == second["id"]
    assert ok(reserve_in(api, group, at(9, 30), at(10, 30), user="cho"), 201)["resource_id"] == third["id"]
    assert ok(reserve_in(api, group, at(10), at(11), user="dan"), 201)["resource_id"] == first["id"]


def test_a_group_with_nothing_free_refuses_with_none_free(api):
    group = label("pool")
    resources = family(api, 2, group=group)
    for resource in resources:
        ok(reserve(api, resource, at(9), at(10), user="ben"), 201)
    refused(reserve_in(api, group, at(9, 45), at(10, 15)), 409, "none_free")
    assert [len(held(api, resource)) for resource in resources] == [1, 1]
    assert ok(reserve_in(api, group, at(10), at(11)), 201)["resource_id"] == resources[0]["id"]


def test_a_group_booking_passes_over_every_resource_that_would_refuse_it(api):
    group = label("pool")
    shut, tiny, limited, closed, brief, fine = family(api, 6, group=group)
    ok(change(api, shut, opens="12:00", closes="18:00"))
    ok(change(api, tiny, capacity=2))
    ok(change(api, limited, daily_limit=1))
    ok(reserve(api, limited, at(15), at(16), user="ana"), 201)
    ok(close(api, closed, at(8), at(12)), 201)
    ok(change(api, brief, max_minutes=30))
    assert ok(reserve_in(api, group, at(9), at(10), user="ana", party_size=4), 201)["resource_id"] == fine["id"]
    assert ok(reserve_in(api, group, at(13), at(14), user="ben"), 201)["resource_id"] == shut["id"]
    assert ok(reserve_in(api, group, at(9), at(10), user="ben"), 201)["resource_id"] == tiny["id"]
    assert ok(reserve_in(api, group, at(9), at(10), user="cho", party_size=3), 201)["resource_id"] == limited["id"]
    assert ok(reserve_in(api, group, at(9), at(9, 30), user="dan", party_size=3), 201)["resource_id"] == brief["id"]
    refused(reserve_in(api, group, at(9), at(10), user="eve", party_size=3), 409, "none_free")
    refused(reserve_in(api, group, at(9), at(10), user="ana", party_size=1), 409, "none_free")


def test_a_group_booking_is_checked_before_any_resource_is_looked_at(api):
    group = label("pool")
    resource, = family(api, 1, group=group)
    ok(reserve(api, resource, at(9), at(10), user="ben"), 201)
    path = f"/groups/{group}/bookings"
    refused(api.post(path, json={"title": "Planning", "start": at(9), "end": at(10)}), 401, "user_required")
    refused(api.post(path, user="ana", json={"title": "Planning", "start": at(9)}), 400, "invalid_request")
    refused(api.post(path, user="ana", json=["Planning"]), 400, "invalid_request")
    refused(reserve_in(api, group, title="  "), 422, "invalid_title")
    refused(reserve_in(api, group, party_size=0), 422, "invalid_party")
    refused(reserve_in(api, group, notes="n" * 1001), 422, "invalid_notes")
    refused(reserve_in(api, group, start="noon"), 422, "invalid_time")
    refused(reserve_in(api, group, start=at(9, 5)), 422, "invalid_interval")
    refused(reserve_in(api, group, start=at(9, day=-40), end=at(10, day=-40)), 422, "in_the_past")
    assert len(held(api, resource)) == 1


def test_a_group_with_no_resource_left_is_not_found(api):
    refused(reserve_in(api, label("nobody")), 404, "not_found")
    refused(reserve_in(api, "No Such Group"), 404, "not_found")
    group = label("pool")
    first, second = family(api, 2, group=group)
    ok(retire(api, first))
    assert ok(reserve_in(api, group, at(9), at(10)), 201)["resource_id"] == second["id"]
    ok(retire(api, second))
    refused(reserve_in(api, group, at(11), at(12)), 404, "not_found")
    refused(api.post(f"/groups/{group}/bookings", user="ana", json={"title": ""}), 404, "not_found")
    refused(api.post(f"/groups/{group}/bookings", json={"title": ""}), 401, "user_required")
    assert held(api, first) == []


def test_a_resource_that_leaves_a_group_takes_no_more_of_its_bookings(api):
    group, other = label("pool"), label("pool")
    first, second = family(api, 2, group=group)
    ok(change(api, first, group=other))
    assert ok(reserve_in(api, group, at(9), at(10)), 201)["resource_id"] == second["id"]
    assert ok(reserve_in(api, other, at(9), at(10)), 201)["resource_id"] == first["id"]
    ok(change(api, second, group=None))
    refused(reserve_in(api, group, at(11), at(12)), 404, "not_found")


@pytest.mark.req("R-036")
def test_a_repeated_group_request_returns_the_booking_made_the_first_time(api):
    group, key, user = label("pool"), unique("key"), someone()
    first, second = family(api, 2, group=group)
    made = ok(reserve_in(api, group, at(9), at(10), user=user, key=key), 201)
    again = ok(reserve_in(api, group, at(9), at(10), user=user, key=key), 200)
    assert whole(again) == whole(made) and made["resource_id"] == first["id"]
    assert ok(reserve_in(api, group, at(13), at(14), user=user, key=key, title=""), 200)["id"] == made["id"]
    assert held(api, second) == []
    assert ok(reserve_in(api, group, at(9), at(10), user=user), 201)["resource_id"] == second["id"]


@pytest.mark.req("R-062")
def test_each_resource_of_a_group_is_taken_once_when_requests_arrive_together(api):
    for _ in range(3):
        group = label("pool")
        resources = family(api, 3, group=group)
        users = [someone() for _ in range(9)]
        responses = together([lambda user=user: reserve_in(api, group, at(9), at(10), user=user) for user in users])
        assert sorted(response.status_code for response in responses) == [201] * 3 + [409] * 6
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "none_free")
        made = [response.json() for response in responses if response.status_code == 201]
        assert sorted(booking["resource_id"] for booking in made) == sorted(ids(resources))
        assert [len(held(api, resource)) for resource in resources] == [1, 1, 1]
