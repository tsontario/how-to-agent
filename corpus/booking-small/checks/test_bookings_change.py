import pytest

from helpers import at, booking_view, ok, refused, slot_from_now


def change(api, booking, user="ana", **fields):
    return api.patch(f"/bookings/{booking['id']}", user=user, json=fields)


@pytest.mark.req("R-011")
def test_the_owner_can_cancel_a_booking(api):
    booking = api.booking(api.resource(), at(9), at(10), user="ana")
    cancelled = booking_view(ok(api.post(f"/bookings/{booking['id']}/cancel", user="ana")))
    assert cancelled == {**booking, "status": "cancelled"}
    assert api.see_booking(booking) == cancelled


@pytest.mark.req("R-011")
def test_a_cancelled_booking_no_longer_holds_its_interval(api):
    resource = api.resource()
    api.cancel(api.booking(resource, at(9), at(10), user="ana"))
    again = api.booking(resource, at(9), at(10), user="ben")
    assert api.bookings(resource, at(0), at(0, day=1)) == [again]


@pytest.mark.req("R-012")
def test_changing_the_title_leaves_the_rest_alone(api):
    booking = api.booking(api.resource(), at(9), at(10))
    changed = booking_view(ok(change(api, booking, title="  Retrospective ")))
    assert changed == {**booking, "title": "Retrospective"}
    assert api.see_booking(booking) == changed


@pytest.mark.req("R-012")
@pytest.mark.parametrize("fields,start,end", [({"start": at(8, 30)}, at(8, 30), at(10)),
                                              ({"end": at(11, 45)}, at(9), at(11, 45)),
                                              ({"start": at(14), "end": at(15)}, at(14), at(15)),
                                              ({"start": at(9, 15), "end": at(10, 15)}, at(9, 15), at(10, 15))],
                         ids=["start only", "end only", "both", "moved by 15 minutes over itself"])
def test_changing_the_times_leaves_the_rest_alone(api, fields, start, end):
    booking = api.booking(api.resource(), at(9), at(10))
    changed = booking_view(ok(change(api, booking, **fields)))
    assert changed == {**booking, "start": start, "end": end}
    assert api.see_booking(booking) == changed


@pytest.mark.req("R-012")
def test_everything_can_be_changed_at_once(api):
    booking = api.booking(api.resource(), at(9), at(10))
    changed = booking_view(ok(change(api, booking, title="Workshop", start=at(13), end=at(16))))
    assert changed == {**booking, "title": "Workshop", "start": at(13), "end": at(16)}


@pytest.mark.req("R-012")
def test_a_moved_booking_frees_its_old_interval_and_holds_its_new_one(api):
    resource = api.resource()
    booking = api.booking(resource, at(9), at(10), user="ana")
    assert change(api, booking, start=at(13), end=at(14)).status_code == 200
    api.booking(resource, at(9), at(10), user="ben")
    response = api.post(f"/resources/{resource['id']}/bookings", user="ben",
                        json={"title": "Late", "start": at(13, 30), "end": at(14, 30)})
    refused(response, 409, "conflict")


@pytest.mark.req("R-012")
def test_a_booking_can_be_moved_to_touch_another(api):
    resource = api.resource()
    api.booking(resource, at(9), at(10), user="ben")
    booking = api.booking(resource, at(13), at(14), user="ana")
    assert change(api, booking, start=at(10), end=at(11)).status_code == 200


@pytest.mark.req("R-012")
@pytest.mark.parametrize("fields", [{"start": at(9, 30), "end": at(10, 30)}, {"start": at(9, 45)}, {"start": at(8), "end": at(11)}],
                         ids=["both", "start only", "around it"])
def test_a_booking_cannot_be_moved_onto_another(api, fields):
    resource = api.resource()
    api.booking(resource, at(9), at(10), user="ben")
    booking = api.booking(resource, at(10), at(11), user="ana")
    refused(change(api, booking, title="Moved", **fields), 409, "conflict")
    assert api.see_booking(booking) == booking


BAD_CHANGES = {
    "blank title": ({"title": "   "}, "invalid_title"),
    "title of 201 characters": ({"title": "t" * 201}, "invalid_title"),
    "start not an instant": ({"start": at(9).replace("Z", "+00:00")}, "invalid_time"),
    "end not an instant": ({"end": "noon"}, "invalid_time"),
    "start off a slot boundary": ({"start": at(9, 20)}, "invalid_interval"),
    "end at the start": ({"end": at(9)}, "invalid_interval"),
    "start after the end": ({"start": at(10, 30)}, "invalid_interval"),
    "longer than 8 hours": ({"end": at(17, 15)}, "invalid_interval"),
    "start in the past": ({"start": slot_from_now(-15), "end": slot_from_now(60)}, "in_the_past"),
}


@pytest.mark.req("R-012")
@pytest.mark.parametrize("fields,code", BAD_CHANGES.values(), ids=BAD_CHANGES.keys())
def test_a_bad_change_is_refused_and_changes_nothing(api, fields, code):
    booking = api.booking(api.resource(), at(9), at(10))
    refused(change(api, booking, **fields), 422, code)
    assert api.see_booking(booking) == booking


@pytest.mark.req("R-013")
def test_another_user_cannot_change_a_booking(api):
    booking = api.booking(api.resource(), at(9), at(10), user="ana")
    refused(change(api, booking, user="ben", title="Mine now"), 403, "forbidden")
    refused(change(api, booking, user="ben", start=at(13), end=at(14)), 403, "forbidden")
    assert api.see_booking(booking) == booking


@pytest.mark.req("R-013")
def test_another_user_cannot_cancel_a_booking(api):
    booking = api.booking(api.resource(), at(9), at(10), user="ana")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ben"), 403, "forbidden")
    assert api.see_booking(booking) == booking


@pytest.mark.req("R-013")
def test_a_cancelled_booking_cannot_be_changed_or_cancelled_again(api):
    booking = api.cancel(api.booking(api.resource(), at(9), at(10), user="ana"))
    refused(change(api, booking, title="Back again"), 409, "already_cancelled")
    refused(change(api, booking, start=at(13), end=at(14)), 409, "already_cancelled")
    refused(api.post(f"/bookings/{booking['id']}/cancel", user="ana"), 409, "already_cancelled")
    assert api.see_booking(booking) == booking
