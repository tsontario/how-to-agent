import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from helpers import ID, at, booking_view, refused, slot_from_now


def create(api, resource, user="ana", **fields):
    body = {"title": "Planning", "start": at(9), "end": at(10), **fields}
    return api.post(f"/resources/{resource['id']}/bookings", user=user, json=body)


@pytest.mark.req("R-004")
def test_a_created_booking_is_active_and_belongs_to_the_user(api):
    resource = api.resource()
    response = create(api, resource, user="ana", title="Quarterly review")
    assert response.status_code == 201
    booking = booking_view(response.json())
    assert ID.match(booking["id"])
    assert booking == {"id": booking["id"], "resource_id": resource["id"], "user_id": "ana",
                       "title": "Quarterly review", "start": at(9), "end": at(10), "status": "active"}


@pytest.mark.req("R-004")
def test_booking_ids_are_never_reused(api):
    resource = api.resource()
    ids = [api.booking(resource, at(hour), at(hour + 1))["id"] for hour in range(8, 18, 2)]
    assert len(set(ids)) == 5


@pytest.mark.req("R-004")
def test_whitespace_around_a_title_is_removed(api):
    response = create(api, api.resource(), title="   Stand up \t")
    assert response.status_code == 201
    assert response.json()["title"] == "Stand up"


@pytest.mark.req("R-004")
def test_a_title_may_be_200_characters_once_trimmed(api):
    response = create(api, api.resource(), title=" " + "t" * 200 + " ")
    assert response.status_code == 201
    assert response.json()["title"] == "t" * 200


@pytest.mark.req("R-004")
@pytest.mark.parametrize("title", ["", "   ", "t" * 201], ids=["empty", "blank", "201 characters"])
def test_a_title_of_the_wrong_length_is_refused(api, title):
    refused(create(api, api.resource(), title=title), 422, "invalid_title")


@pytest.mark.req("R-004")
def test_a_booking_cannot_be_given_a_status_or_an_owner_in_the_body(api):
    response = create(api, api.resource(), user="ana", status="cancelled", user_id="ben", id="mine")
    assert response.status_code == 201
    assert response.json()["status"] == "active"
    assert response.json()["user_id"] == "ana"
    assert response.json()["id"] != "mine"


NOT_INSTANTS = {
    "offset instead of Z": at(9).replace("Z", "+00:00"),
    "no Z": at(9).replace("Z", ""),
    "no seconds": at(9).replace(":00Z", "Z"),
    "fraction of a second": at(9).replace("Z", ".000Z"),
    "space instead of T": at(9).replace("T", " "),
    "lower case": at(9).lower(),
    "date only": at(9)[:10],
    "words": "tomorrow at nine",
    "empty": "",
    "month 13": f"{at(9)[:4]}-13-01T09:00:00Z",
    "30 February": f"{int(at(9)[:4]) + 1}-02-30T09:00:00Z",
    "hour 25": at(9).replace("T09", "T25"),
}


@pytest.mark.req("R-005")
@pytest.mark.parametrize("value", NOT_INSTANTS.values(), ids=NOT_INSTANTS.keys())
def test_a_start_that_is_not_an_instant_is_refused(api, value):
    refused(create(api, api.resource(), start=value, end=at(10, day=400)), 422, "invalid_time")


@pytest.mark.req("R-005")
@pytest.mark.parametrize("value", [at(10).replace("Z", "+00:00"), at(10)[:10], "later"],
                         ids=["offset instead of Z", "date only", "words"])
def test_an_end_that_is_not_an_instant_is_refused(api, value):
    refused(create(api, api.resource(), end=value), 422, "invalid_time")


BAD_INTERVALS = {
    "start off a slot boundary": (at(9, 10), at(10)),
    "end off a slot boundary": (at(9), at(10, 5)),
    "start with seconds": (at(9, 0, 30), at(10)),
    "end with seconds": (at(9), at(10, 0, 1)),
    "end equal to start": (at(9), at(9)),
    "end before start": (at(10), at(9)),
    "longer than 8 hours": (at(9), at(17, 15)),
}


@pytest.mark.req("R-005")
@pytest.mark.parametrize("start,end", BAD_INTERVALS.values(), ids=BAD_INTERVALS.keys())
def test_a_bad_interval_is_refused(api, start, end):
    refused(create(api, api.resource(), start=start, end=end), 422, "invalid_interval")


@pytest.mark.req("R-005")
@pytest.mark.parametrize("start,end", [(at(9), at(17)), (at(9, 45), at(10)), (at(22), at(2, day=1))],
                         ids=["exactly 8 hours", "15 minutes", "across midnight"])
def test_a_good_interval_is_accepted(api, start, end):
    response = create(api, api.resource(), start=start, end=end)
    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == (start, end)


@pytest.mark.req("R-006")
@pytest.mark.parametrize("start,end", [(slot_from_now(-15), slot_from_now(45)),
                                       (slot_from_now(-24 * 60), slot_from_now(-23 * 60)),
                                       ("2020-01-06T09:00:00Z", "2020-01-06T10:00:00Z")],
                         ids=["began a moment ago", "yesterday", "years ago"])
def test_a_booking_that_begins_in_the_past_is_refused(api, start, end):
    refused(create(api, api.resource(), start=start, end=end), 422, "in_the_past")


@pytest.mark.req("R-006")
def test_a_booking_that_begins_shortly_is_accepted(api):
    assert create(api, api.resource(), start=slot_from_now(30), end=slot_from_now(90)).status_code == 201


OVERLAPS = {
    "the same interval": (at(9), at(11)),
    "over its start": (at(8), at(9, 15)),
    "over its end": (at(10, 45), at(12)),
    "inside it": (at(9, 30), at(10)),
    "around it": (at(8), at(12)),
}


@pytest.mark.req("R-007")
@pytest.mark.parametrize("start,end", OVERLAPS.values(), ids=OVERLAPS.keys())
def test_an_overlapping_booking_is_refused(api, start, end):
    resource = api.resource()
    api.booking(resource, at(9), at(11), user="ana")
    for user in ("ana", "ben"):
        refused(create(api, resource, user=user, start=start, end=end), 409, "conflict")


@pytest.mark.req("R-007")
def test_bookings_that_only_touch_do_not_conflict(api):
    resource = api.resource()
    api.booking(resource, at(9), at(11))
    assert create(api, resource, start=at(8), end=at(9)).status_code == 201
    assert create(api, resource, start=at(11), end=at(12)).status_code == 201


@pytest.mark.req("R-007")
def test_bookings_on_different_resources_do_not_conflict(api):
    api.booking(api.resource(), at(9), at(11))
    assert create(api, api.resource(), start=at(9), end=at(11)).status_code == 201


def race(api, resource, intervals):
    """Send every request at once, each for a different User, and return the responses."""
    barrier = threading.Barrier(len(intervals))

    def send(numbered):
        number, (start, end) = numbered
        barrier.wait()
        return create(api, resource, user=f"user-{number}", start=start, end=end)

    with ThreadPoolExecutor(len(intervals)) as pool:
        return list(pool.map(send, enumerate(intervals)))


@pytest.mark.req("R-008")
def test_only_one_of_many_requests_made_together_succeeds(api):
    for day in range(5):
        resource = api.resource()
        # Every pair of these overlaps, because all of them cover 10:00 to 10:15.
        intervals = [(at(9, day=day), at(11, day=day)), (at(10, day=day), at(10, 15, day=day)),
                     (at(9, 30, day=day), at(12, day=day)), (at(10, day=day), at(13, day=day))] * 3
        responses = race(api, resource, intervals)
        assert sorted(response.status_code for response in responses) == [201] + [409] * 11
        for response in responses:
            if response.status_code == 409:
                refused(response, 409, "conflict")
        assert len(api.bookings(resource, at(0, day=day), at(0, day=day + 1))) == 1
