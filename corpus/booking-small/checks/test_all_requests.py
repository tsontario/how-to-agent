import pytest

from helpers import at, refused, slot_from_now, unique

GOOD = {"title": "Planning", "start": at(9), "end": at(10)}
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def resource(api):
    return api.resource()


@pytest.fixture
def booking(api, resource):
    return api.booking(resource, at(9), at(10), user="ana")


@pytest.mark.req("R-015")
@pytest.mark.parametrize("user", [None, ""], ids=["no header", "empty header"])
def test_writing_a_booking_needs_a_user(api, resource, booking, user):
    refused(api.post(f"/resources/{resource['id']}/bookings", user=user, json={**GOOD, "start": at(11), "end": at(12)}),
            401, "user_required")
    refused(api.patch(f"/bookings/{booking['id']}", user=user, json={"title": "Changed"}), 401, "user_required")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user=user), 401, "user_required")
    assert api.bookings(resource, at(0), at(0, day=1)) == [booking]


@pytest.mark.req("R-015")
def test_other_requests_need_no_user(api, resource, booking):
    assert api.post("/resources", json={"name": unique("Annex")}).status_code == 201
    for path in ("/resources", f"/resources/{resource['id']}", f"/bookings/{booking['id']}"):
        assert api.get(path).status_code == 200
    for path in ("bookings", "availability"):
        assert api.get(f"/resources/{resource['id']}/{path}", params={"from": at(8), "to": at(12)}).status_code == 200


@pytest.mark.req("R-016")
def test_a_refusal_has_a_code_and_a_message(api):
    response = api.get("/resources/no-such-resource")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert isinstance(error["message"], str)


@pytest.mark.req("R-016")
@pytest.mark.parametrize("method,path,options", [
    ("GET", "/resources/{id}", {}),
    ("GET", "/resources/{id}/bookings", {"params": {"from": at(8), "to": at(12)}}),
    ("POST", "/resources/{id}/bookings", {"user": "ana", "json": GOOD}),
    ("GET", "/resources/{id}/availability", {"params": {"from": at(8), "to": at(12)}}),
    ("GET", "/bookings/{id}", {}),
    ("PATCH", "/bookings/{id}", {"user": "ana", "json": {"title": "Changed"}}),
    ("POST", "/bookings/{id}/cancel", {"user": "ana"}),
], ids=["fetch Resource", "list Bookings", "create Booking", "availability", "fetch Booking", "change Booking", "cancel Booking"])
def test_something_that_does_not_exist_is_not_found(api, method, path, options):
    refused(api.call(method, path.format(id=unique("x").split()[0]), **options), 404, "not_found")


@pytest.mark.req("R-016")
@pytest.mark.parametrize("body", ["[1, 2]", '"Room"', '{"name": ', "", "7"],
                         ids=["a list", "a string", "cut short", "nothing", "a number"])
def test_a_body_that_is_not_a_json_object_is_refused(api, resource, booking, body):
    refused(api.post("/resources", data=body, headers=JSON), 400, "invalid_request")
    refused(api.post(f"/resources/{resource['id']}/bookings", user="ana", data=body, headers=JSON), 400, "invalid_request")
    refused(api.patch(f"/bookings/{booking['id']}", user="ana", data=body, headers=JSON), 400, "invalid_request")


@pytest.mark.req("R-016")
@pytest.mark.parametrize("body", [{}, {"title": "Planning"}, {"name": 7}, {"name": ["Room"]}],
                         ids=["empty", "no name", "name a number", "name a list"])
def test_a_misshapen_resource_is_refused(api, body):
    refused(api.post("/resources", json=body), 400, "invalid_request")


@pytest.mark.req("R-016")
@pytest.mark.parametrize("body", [
    {key: GOOD[key] for key in ("start", "end")},
    {key: GOOD[key] for key in ("title", "end")},
    {key: GOOD[key] for key in ("title", "start")},
    {**GOOD, "title": 7},
    {**GOOD, "start": 1830000000},
    {**GOOD, "end": True},
], ids=["no title", "no start", "no end", "title a number", "start a number", "end a boolean"])
def test_a_misshapen_booking_is_refused(api, resource, body):
    refused(api.post(f"/resources/{resource['id']}/bookings", user="ana", json=body), 400, "invalid_request")
    assert api.bookings(resource, at(0), at(0, day=1)) == []


@pytest.mark.req("R-016")
@pytest.mark.parametrize("body", [{}, {"status": "cancelled"}, {"title": 7}, {"start": 1830000000}, {"title": "Fine", "end": False}],
                         ids=["empty", "names nothing changeable", "title a number", "start a number", "end a boolean"])
def test_a_misshapen_change_is_refused(api, booking, body):
    refused(api.patch(f"/bookings/{booking['id']}", user="ana", json=body), 400, "invalid_request")
    assert api.see_booking(booking) == booking


@pytest.mark.req("R-016")
@pytest.mark.parametrize("params", [{}, {"from": at(8)}, {"to": at(12)}], ids=["neither", "no to", "no from"])
def test_a_window_with_a_part_missing_is_refused(api, resource, params):
    for path in ("bookings", "availability"):
        refused(api.get(f"/resources/{resource['id']}/{path}", params=params), 400, "invalid_request")


@pytest.mark.req("R-016")
@pytest.mark.parametrize("value", ["yes", "1", "TRUE", ""])
def test_include_cancelled_must_be_true_or_false(api, resource, value):
    params = {"from": at(8), "to": at(12), "include_cancelled": value}
    refused(api.get(f"/resources/{resource['id']}/bookings", params=params), 400, "invalid_request")


# When several reasons apply, the one listed first in section 4 of the Spec is given.

@pytest.mark.req("R-016")
def test_user_required_comes_before_not_found_and_invalid_request(api, booking):
    refused(api.post("/resources/no-such-resource/bookings", json=GOOD), 401, "user_required")
    refused(api.patch("/bookings/no-such-booking", json={"title": "Changed"}), 401, "user_required")
    refused(api.post("/bookings/no-such-booking/cancel"), 401, "user_required")
    refused(api.patch(f"/bookings/{booking['id']}", json={}), 401, "user_required")


@pytest.mark.req("R-016")
def test_not_found_comes_before_invalid_request(api):
    refused(api.post("/resources/no-such-resource/bookings", user="ana", json={"title": 7}), 404, "not_found")
    refused(api.patch("/bookings/no-such-booking", user="ana", json={}), 404, "not_found")
    for path in ("bookings", "availability"):
        refused(api.get(f"/resources/no-such-resource/{path}"), 404, "not_found")


@pytest.mark.req("R-016")
def test_invalid_request_comes_before_forbidden_and_the_field_rules(api, resource, booking):
    refused(api.patch(f"/bookings/{booking['id']}", user="ben", json={}), 400, "invalid_request")
    refused(api.post(f"/resources/{resource['id']}/bookings", user="ana", json={"title": "", "start": "soon"}),
            400, "invalid_request")
    params = {"from": "soon", "to": at(12), "include_cancelled": "maybe"}
    refused(api.get(f"/resources/{resource['id']}/bookings", params=params), 400, "invalid_request")


@pytest.mark.req("R-016")
def test_forbidden_comes_before_already_cancelled_and_the_field_rules(api, booking):
    refused(api.patch(f"/bookings/{booking['id']}", user="ben", json={"title": "", "start": "soon"}), 403, "forbidden")
    api.cancel(booking, user="ana")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ben"), 403, "forbidden")
    refused(api.patch(f"/bookings/{booking['id']}", user="ben", json={"title": "Changed"}), 403, "forbidden")


@pytest.mark.req("R-016")
def test_already_cancelled_comes_before_the_field_rules(api, booking):
    api.cancel(booking, user="ana")
    for body in ({"title": ""}, {"start": "soon"}, {"end": at(9)}):
        refused(api.patch(f"/bookings/{booking['id']}", user="ana", json=body), 409, "already_cancelled")


@pytest.mark.req("R-016")
def test_the_field_rules_come_in_their_listed_order(api, resource, booking):
    def create(**fields):
        return api.post(f"/resources/{resource['id']}/bookings", user="ben", json={**GOOD, **fields})

    past = slot_from_now(-60)
    refused(create(title=" ", start="soon"), 422, "invalid_title")
    refused(create(start=at(9, 20), end="later"), 422, "invalid_time")
    refused(create(start=past, end=past), 422, "invalid_interval")
    refused(create(start=slot_from_now(-50), end=slot_from_now(60)), 422, "invalid_interval")
    refused(create(title=" ", start=at(9), end=at(10)), 422, "invalid_title")
    refused(create(start=at(9, 5), end=at(10)), 422, "invalid_interval")
    assert api.bookings(resource, at(0), at(0, day=1)) == [booking]


@pytest.mark.req("R-016")
def test_a_refused_request_changes_nothing(api, resource, booking):
    refused(api.post(f"/resources/{resource['id']}/bookings", user="ben", json=GOOD), 409, "conflict")
    other = api.booking(resource, at(11), at(12), user="ana")
    refused(api.patch(f"/bookings/{other['id']}", user="ana", json={"title": "Moved", "start": at(9, 30)}), 409, "conflict")
    assert api.see_booking(other) == other
    assert api.bookings(resource, at(0), at(0, day=1), include_cancelled="true") == [booking, other]
    refused(api.post("/resources", json={"name": resource["name"].upper()}), 409, "name_taken")
    assert [found for found in api.resources() if found["name"].lower() == resource["name"].lower()] == [resource]
