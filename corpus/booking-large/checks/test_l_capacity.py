"""R-054 to R-060: capacity, features and groups of a Resource, and the party size and notes of a Booking."""

import uuid

import pytest

from helpers import at, ok, refused, unique
from large import alter, call_off, extras, family, fetch, free_in, held, ids, label, reserve, whole
from medium import change, history, repeat, retire, room, see, settings

NOTHING = {"capacity": 0, "features": [], "group": None}


@pytest.mark.req("R-054")
def test_a_resource_has_no_capacity_features_or_group_unless_they_are_given(api):
    assert extras(room(api)) == NOTHING
    given = {"capacity": 12, "features": ["whiteboard", "projector", "a-1"], "group": label("floor")}
    resource = room(api, **given)
    assert extras(resource) == given
    assert extras(see(api, resource)) == given
    assert extras(next(entry for entry in ok(api.get("/resources")) if entry["id"] == resource["id"])) == given
    most = {"capacity": 1000, "features": [f"feature-{n}" for n in reversed(range(20))], "group": uuid.uuid4().hex[:30]}
    assert extras(room(api, **most)) == most


@pytest.mark.req("R-054")
def test_capacity_features_and_group_can_be_changed_one_at_a_time(api):
    resource = room(api, capacity=4, features=["projector"], group=label("floor"), daily_limit=2)
    after = ok(change(api, resource, capacity=6))
    assert extras(after) == {**extras(resource), "capacity": 6}
    after = ok(change(api, resource, features=["phone", "projector", "blinds"]))
    assert extras(after) == {**extras(resource), "capacity": 6, "features": ["phone", "projector", "blinds"]}
    assert extras(ok(change(api, resource, group=None))) == {"capacity": 6, "features": ["phone", "projector", "blinds"], "group": None}
    assert extras(ok(change(api, resource, features=[], capacity=0))) == NOTHING
    assert extras(see(api, resource)) == NOTHING
    assert settings(see(api, resource)) == settings(resource)


BAD_EXTRAS = {
    "negative capacity": {"capacity": -1}, "capacity above 1000": {"capacity": 1001}, "capacity with a fraction": {"capacity": 2.5},
    "21 features": {"features": [f"feature-{n}" for n in range(21)]}, "the same feature twice": {"features": ["phone", "tv", "phone"]},
    "a feature with a capital": {"features": ["Projector"]}, "a feature with a space": {"features": ["big screen"]},
    "an empty feature": {"features": ["phone", ""]}, "a feature of 31 characters": {"features": ["f" * 31]},
    "a feature with an underscore": {"features": ["big_screen"]}, "an empty group": {"group": ""},
    "a group with a capital": {"group": "Floor-2"}, "a group of 31 characters": {"group": "g" * 31}, "a group with a space": {"group": "floor 2"},
}


@pytest.mark.req("R-054")
@pytest.mark.parametrize("fields", BAD_EXTRAS.values(), ids=BAD_EXTRAS.keys())
def test_a_bad_capacity_feature_or_group_is_refused(api, fields):
    name = unique("Fitted")
    refused(api.post("/resources", json={"name": name, **fields}), 422, "invalid_setting")
    assert name not in [resource["name"] for resource in ok(api.get("/resources"))]
    resource = room(api, capacity=4, features=["phone"], group="floor-1")
    refused(change(api, resource, **fields), 422, "invalid_setting")
    assert extras(see(api, resource)) == extras(resource)


WRONG_TYPES = {
    "capacity as a string": {"capacity": "12"}, "capacity as null": {"capacity": None}, "features as a string": {"features": "phone"},
    "features as numbers": {"features": [1, 2]}, "features as null": {"features": None}, "a null among the features": {"features": ["phone", None]},
    "group as a number": {"group": 2}, "group as a list": {"group": ["floor-2"]},
}


@pytest.mark.req("R-016", "R-054")
@pytest.mark.parametrize("fields", WRONG_TYPES.values(), ids=WRONG_TYPES.keys())
def test_capacity_features_and_group_must_have_the_right_type(api, fields):
    refused(api.post("/resources", json={"name": unique("Fitted"), **fields}), 400, "invalid_request")
    resource = room(api)
    refused(change(api, resource, **fields), 400, "invalid_request")
    assert extras(see(api, resource)) == NOTHING


@pytest.mark.req("R-055")
def test_a_booking_is_for_one_person_unless_a_party_size_is_given(api):
    resource = room(api)
    alone = ok(reserve(api, resource, at(9), at(10)), 201)
    crowd = ok(reserve(api, resource, at(10), at(11), party_size=1000), 201)
    assert (alone["party_size"], crowd["party_size"]) == (1, 1000)
    assert fetch(api, crowd)["party_size"] == 1000
    assert [booking["party_size"] for booking in held(api, resource)] == [1, 1000]
    assert ok(call_off(api, crowd))["party_size"] == 1000


@pytest.mark.req("R-055")
@pytest.mark.parametrize("party", [0, -3, 1001, 2.5], ids=["none", "negative", "above 1000", "a fraction"])
def test_a_bad_party_size_is_refused(api, party):
    resource = room(api)
    refused(reserve(api, resource, party_size=party), 422, "invalid_party")
    assert held(api, resource) == []


@pytest.mark.req("R-016", "R-055", "R-057")
def test_party_size_and_notes_must_have_the_right_type(api):
    resource = room(api)
    refused(reserve(api, resource, party_size="4"), 400, "invalid_request")
    refused(reserve(api, resource, party_size=[4]), 400, "invalid_request")
    refused(reserve(api, resource, notes=4), 400, "invalid_request")
    refused(reserve(api, resource, notes=["bring", "cables"]), 400, "invalid_request")
    booking = whole(ok(reserve(api, resource), 201))
    refused(alter(api, booking, party_size="4"), 400, "invalid_request")
    refused(alter(api, booking, notes=4), 400, "invalid_request")
    assert held(api, resource) == [booking]


@pytest.mark.req("R-056")
def test_a_booking_cannot_be_for_more_people_than_the_resource_holds(api):
    resource = room(api, capacity=8)
    refused(reserve(api, resource, at(9), at(10), party_size=9), 422, "over_capacity")
    assert held(api, resource) == []
    assert ok(reserve(api, resource, at(9), at(10), party_size=8), 201)["party_size"] == 8
    booking = whole(ok(reserve(api, resource, at(11), at(12)), 201))
    refused(alter(api, booking, party_size=9), 422, "over_capacity")
    refused(alter(api, booking, party_size=20, title="Bigger"), 422, "over_capacity")
    assert fetch(api, booking) == booking
    assert ok(alter(api, booking, party_size=8))["party_size"] == 8
    assert ok(reserve(api, room(api), party_size=1000), 201)["party_size"] == 1000


@pytest.mark.req("R-056")
def test_lowering_the_capacity_leaves_bookings_as_they_are(api):
    resource = room(api, capacity=10)
    booking = whole(ok(reserve(api, resource, at(9), at(10), party_size=10), 201))
    ok(change(api, resource, capacity=4))
    assert held(api, resource) == [booking]
    refused(reserve(api, resource, at(11), at(12), party_size=5), 422, "over_capacity")
    assert ok(alter(api, booking, start=at(13), end=at(14)))["party_size"] == 10
    assert ok(alter(api, booking, party_size=4))["party_size"] == 4
    refused(alter(api, booking, party_size=10), 422, "over_capacity")


@pytest.mark.req("R-057")
def test_a_booking_has_empty_notes_unless_some_are_given(api):
    resource = room(api)
    assert ok(reserve(api, resource, at(9), at(10)), 201)["notes"] == ""
    text = "  Bring the adapter.\n\tSecond line, with \"quotes\", a comma and an é.  "
    kept = ok(reserve(api, resource, at(10), at(11), notes=text), 201)
    assert kept["notes"] == text
    assert fetch(api, kept)["notes"] == text
    assert ok(reserve(api, resource, at(11), at(12), notes="n" * 1000), 201)["notes"] == "n" * 1000
    refused(reserve(api, resource, at(12), at(13), notes="n" * 1001), 422, "invalid_notes")
    assert len(held(api, resource)) == 3


@pytest.mark.req("R-058")
def test_party_size_and_notes_can_be_changed_like_a_title(api):
    resource = room(api, capacity=10)
    booking = whole(ok(reserve(api, resource, at(9), at(10), party_size=2, notes="first"), 201))
    after = whole(ok(alter(api, booking, party_size=5)))
    assert after == {**booking, "party_size": 5}
    after = whole(ok(alter(api, booking, notes=" second ", title="Review")))
    assert after == {**booking, "party_size": 5, "notes": " second ", "title": "Review"}
    assert fetch(api, booking) == after
    assert whole(ok(alter(api, booking, party_size=5, notes=" second "))) == after
    refused(alter(api, booking, user="ben", party_size=3), 403, "forbidden")
    refused(alter(api, booking, party_size=0), 422, "invalid_party")
    refused(alter(api, booking, notes="n" * 1001, party_size=3), 422, "invalid_notes")
    assert fetch(api, booking) == after
    entries = history(api, booking)
    assert [(entry["action"], entry["by"], entry["changes"]) for entry in entries] == [
        ("created", "ana", {}),
        ("changed", "ana", {"party_size": {"from": 2, "to": 5}}),
        ("changed", "ana", {"notes": {"from": "first", "to": " second "}, "title": {"from": "Planning", "to": "Review"}})]


@pytest.mark.req("R-058")
def test_party_size_and_notes_can_be_changed_together_with_the_time(api):
    resource = room(api)
    booking = whole(ok(reserve(api, resource, at(9), at(10)), 201))
    after = whole(ok(alter(api, booking, start=at(11), end=at(12), party_size=4, notes="moved")))
    assert after == {**booking, "start": at(11), "end": at(12), "party_size": 4, "notes": "moved"}
    assert history(api, booking)[-1]["changes"] == {
        "start": {"from": at(9), "to": at(11)}, "end": {"from": at(10), "to": at(12)},
        "party_size": {"from": 1, "to": 4}, "notes": {"from": "", "to": "moved"}}
    ok(call_off(api, booking))
    refused(alter(api, booking, party_size=2), 409, "already_cancelled")
    refused(alter(api, booking, notes="late"), 409, "already_cancelled")


@pytest.mark.req("R-028", "R-058")
def test_party_size_and_notes_can_still_be_changed_on_a_retired_resource(api):
    resource = room(api, capacity=6)
    booking = whole(ok(reserve(api, resource), 201))
    ok(retire(api, resource))
    assert whole(ok(alter(api, booking, party_size=3, notes="still on"))) == {**booking, "party_size": 3, "notes": "still on"}
    refused(alter(api, booking, party_size=3, start=at(11), end=at(12)), 409, "resource_retired")


@pytest.mark.req("R-058")
def test_the_bookings_of_a_series_are_for_one_person_and_have_no_notes(api):
    series = ok(repeat(api, room(api), count=3), 201)
    assert [(booking["party_size"], booking["notes"]) for booking in series["bookings"]] == [(1, "")] * 3
    assert ok(alter(api, series["bookings"][1], party_size=4, notes="guests"))["party_size"] == 4
    assert [booking["party_size"] for booking in ok(api.get(f"/series/{series['id']}"))["bookings"]] == [1, 4, 1]


def a_wing(api):
    """Four Resources in name order: three in one group, and one outside it that has the same features."""
    group, screen, phone = label("wing"), label("screen"), label("phone")
    small, large, unstated, outside = family(api, 4)
    ok(change(api, small, capacity=4, features=[screen], group=group))
    ok(change(api, large, capacity=12, features=[phone, screen], group=group))
    ok(change(api, unstated, features=[screen, phone], group=group))
    ok(change(api, outside, capacity=12, features=[screen, phone]))
    return group, screen, phone, small, large, unstated, outside


@pytest.mark.req("R-059")
def test_free_resources_can_be_narrowed_by_capacity_features_and_group(api):
    group, screen, phone, small, large, unstated, outside = a_wing(api)
    assert free_in(api, group=group) == ids([small, large, unstated])
    assert free_in(api, group=group, min_capacity=5) == ids([large])
    assert free_in(api, group=group, min_capacity=4) == ids([small, large])
    assert free_in(api, group=group, min_capacity=1) == ids([small, large])
    assert free_in(api, group=group, min_capacity=13) == []
    assert free_in(api, group=group, features=phone) == ids([large, unstated])
    assert free_in(api, features=f"{screen},{phone}") == ids([large, unstated, outside])
    assert free_in(api, features=f"{phone},{screen}", min_capacity=10) == ids([large, outside])
    assert free_in(api, features=screen) == ids([small, large, unstated, outside])
    assert free_in(api, group=label("empty")) == []
    assert free_in(api, features=label("unknown")) == []
    assert [resource["capacity"] for resource in ok(api.get("/free-resources", params={
        "start": at(9), "end": at(10), "group": group}))] == [4, 12, 0]


@pytest.mark.req("R-059")
def test_narrowed_free_resources_are_still_only_the_free_ones(api):
    group, screen, phone, small, large, unstated, outside = a_wing(api)
    ok(reserve(api, large, at(9), at(10)), 201)
    ok(retire(api, unstated))
    assert free_in(api, at(9, 30), at(10, 30), group=group) == ids([small])
    assert free_in(api, at(10), at(11), group=group) == ids([small, large])
    assert free_in(api, at(9), at(10), features=phone) == ids([outside])


BAD_NARROWING = {
    "a capacity of 0": {"min_capacity": "0"}, "a capacity above 1000": {"min_capacity": "1001"}, "a capacity in words": {"min_capacity": "many"},
    "a capacity with a fraction": {"min_capacity": "2.5"}, "a negative capacity": {"min_capacity": "-1"}, "no feature": {"features": ""},
    "a feature with a capital": {"features": "Projector"}, "an empty feature in the list": {"features": "phone,,tv"},
    "a feature with a space": {"features": "big screen"}, "no group": {"group": ""}, "a group with a capital": {"group": "Floor"},
    "two groups": {"group": "floor-1,floor-2"},
}


@pytest.mark.req("R-016", "R-059")
@pytest.mark.parametrize("params", BAD_NARROWING.values(), ids=BAD_NARROWING.keys())
def test_bad_narrowing_of_free_resources_is_refused(api, params):
    refused(api.get("/free-resources", params={"start": at(9), "end": at(10), **params}), 400, "invalid_request")
    refused(api.get("/free-resources", params={"start": "noon", "end": at(10), **params}), 400, "invalid_request")


@pytest.mark.req("R-060")
def test_the_list_of_resources_can_be_narrowed_by_features_and_group(api):
    group, screen, phone, small, large, unstated, outside = a_wing(api)

    def listed(**params):
        return [resource["id"] for resource in ok(api.get("/resources", params=params))]

    assert listed(group=group) == ids([small, large, unstated])
    assert listed(features=phone) == ids([large, unstated, outside])
    assert listed(features=f"{phone},{screen}", group=group) == ids([large, unstated])
    assert listed(features=screen) == ids([small, large, unstated, outside])
    assert listed(group=label("empty")) == [] and listed(features=label("unknown")) == []
    ok(reserve(api, large, at(9), at(10)), 201)
    ok(retire(api, small))
    assert listed(group=group) == ids([large, unstated])
    assert listed(group=group, include_retired="true") == ids([small, large, unstated])
    assert listed(group=group, features=screen, include_retired="true") == ids([small, large, unstated])


@pytest.mark.req("R-016", "R-060")
@pytest.mark.parametrize("params", [{"features": ""}, {"features": "Projector"}, {"features": "phone,,tv"}, {"group": ""},
                                    {"group": "Floor"}, {"group": "floor-1,floor-2"}],
                         ids=["no feature", "a capital", "an empty feature", "no group", "a group with a capital", "two groups"])
def test_bad_narrowing_of_the_list_of_resources_is_refused(api, params):
    refused(api.get("/resources", params=params), 400, "invalid_request")
