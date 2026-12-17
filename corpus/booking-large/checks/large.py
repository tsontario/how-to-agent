"""Shared pieces for the Large rung's own checks. The Small and Medium rungs' checks and helpers apply here too."""

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

from helpers import BASE, FORMAT, at, ok
from medium import full

RULES = ("min_minutes", "max_minutes", "min_notice_minutes", "max_days_ahead", "weekly_limit")
EXTRAS = ("capacity", "features", "group")
CLOSURE = ("id", "resource_id", "title", "start", "end")
ENTRY = ("id", "resource_id", "user_id", "title", "start", "end", "status", "booking_id")
DAY = ("date", "open_minutes", "booked_minutes", "bookings", "free_minutes")
CSV_HEADER = ["id", "user_id", "title", "start", "end", "status", "party_size"]

# The first Monday on or after the day the checks book around.
MONDAY = BASE + timedelta(days=(7 - BASE.weekday()) % 7)


def on(weekday, hour, minute=0, week=0):
    """An instant on a weekday (0 is Monday) of a whole week that begins on a Monday."""
    return (MONDAY + timedelta(days=7 * week + weekday, hours=hour, minutes=minute)).strftime(FORMAT)


def date(day=0):
    return (BASE + timedelta(days=day)).strftime("%Y-%m-%d")


def date_on(weekday, week=0):
    return (MONDAY + timedelta(days=7 * week + weekday)).strftime("%Y-%m-%d")


def from_now():
    """Slot boundaries counted in minutes from the one at or before now, all of them from the same moment."""
    now = datetime.now(timezone.utc)
    floor = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
    return lambda minutes: (floor + timedelta(minutes=minutes)).strftime(FORMAT)


def label(word="tag"):
    """A label no other check uses."""
    return f"{word}-{uuid.uuid4().hex[:10]}"


# Checks compare only the fields the interface defines, so a build may return more.

def rules(body):
    return {key: body[key] for key in RULES}


def extras(body):
    return {key: body[key] for key in EXTRAS}


def whole(booking):
    """A Booking with the fields this rung adds, apart from its version."""
    return {**full(booking), "party_size": booking["party_size"], "notes": booking["notes"]}


def closure_view(body):
    return {key: body[key] for key in CLOSURE}


def entry_view(body):
    return {key: body[key] for key in ENTRY}


def day_view(body):
    return {key: body[key] for key in DAY}


def family(api, count, **fields):
    """Resources whose names put them in the order returned, created in the opposite order."""
    prefix = uuid.uuid4().hex[:12]
    made = [ok(api.post("/resources", json={"name": f"{prefix} room {n}", **fields}), 201) for n in reversed(range(count))]
    return made[::-1]


def matching(version):
    return {} if version is None else {"If-Match": str(version)}


def reserve(api, resource, start=None, end=None, user="ana", key=None, **fields):
    headers = {} if key is None else {"Idempotency-Key": key}
    body = {"title": "Planning", "start": start or at(9), "end": end or at(10), **fields}
    return api.post(f"/resources/{resource['id']}/bookings", user=user, json=body, headers=headers)


def reserve_in(api, group, start=None, end=None, user="ana", key=None, **fields):
    headers = {} if key is None else {"Idempotency-Key": key}
    body = {"title": "Planning", "start": start or at(9), "end": end or at(10), **fields}
    return api.post(f"/groups/{group}/bookings", user=user, json=body, headers=headers)


def alter(api, booking, user="ana", version=None, **fields):
    return api.patch(f"/bookings/{booking['id']}", user=user, json=fields, headers=matching(version))


def call_off(api, booking, user="ana", version=None):
    return api.post(f"/bookings/{booking['id']}/cancel", user=user, headers=matching(version))


def relocate(api, booking, resource, user="ana", version=None):
    return api.post(f"/bookings/{booking['id']}/move", user=user, json={"resource_id": resource["id"]}, headers=matching(version))


def hand(api, booking, to, user="ana", version=None):
    return api.post(f"/bookings/{booking['id']}/transfer", user=user, json={"user_id": to}, headers=matching(version))


def fetch(api, booking):
    return whole(ok(api.get(f"/bookings/{booking['id']}")))


def version_of(api, booking):
    return ok(api.get(f"/bookings/{booking['id']}"))["version"]


def held(api, resource, start=None, end=None, **params):
    """The Bookings on the Resource in a window, by default from the checks' base day on."""
    params = {"from": start or at(0), "to": end or at(0, day=40), **params}
    return [whole(booking) for booking in ok(api.get(f"/resources/{resource['id']}/bookings", params=params))]


def close(api, resource, start=None, end=None, user=None, title="Repairs"):
    body = {"title": title, "start": start or at(9), "end": end or at(10)}
    return api.post(f"/resources/{resource['id']}/closures", user=user, json=body)


def reopen(api, closure, user=None):
    return api.call("DELETE", f"/closures/{closure['id']}", user=user)


def closures(api, resource, start=None, end=None):
    params = {"from": start or at(0, day=-90), "to": end or at(0, day=90)}
    return [closure_view(closure) for closure in ok(api.get(f"/resources/{resource['id']}/closures", params=params))]


def queue(api, resource, start=None, end=None, user="zoe", title="Wanted"):
    body = {"title": title, "start": start or at(9), "end": end or at(10)}
    return api.post(f"/resources/{resource['id']}/waiting", user=user, json=body)


def entry(api, waiting_entry):
    return entry_view(ok(api.get(f"/waiting/{waiting_entry['id']}")))


def waiting(api, resource):
    return [entry_view(found) for found in ok(api.get(f"/resources/{resource['id']}/waiting"))]


def waiting_of(api, user):
    return [entry_view(found) for found in ok(api.get(f"/users/{user}/waiting"))]


def withdraw(api, waiting_entry, user="zoe"):
    return api.post(f"/waiting/{waiting_entry['id']}/withdraw", user=user)


def log(api, resource):
    return ok(api.get(f"/resources/{resource['id']}/history"))


def days(api, resource, first, last):
    return [day_view(day) for day in ok(api.get(f"/resources/{resource['id']}/days", params={"from": first, "to": last}))]


def free_in(api, start=None, end=None, **params):
    params = {"start": start or at(9), "end": end or at(10), **params}
    return [resource["id"] for resource in ok(api.get("/free-resources", params=params))]


def ids(resources):
    return [resource["id"] for resource in resources]


def retitle(api, series, title, user="ana"):
    return api.patch(f"/series/{series['id']}", user=user, json={"title": title})


def extend(api, series, count, user="ana"):
    return api.post(f"/series/{series['id']}/extend", user=user, json={"count": count})


def cancel_many(api, of, start=None, end=None, by=None):
    body = {"from": start or at(0), "to": end or at(0, day=40)}
    return api.post(f"/users/{of}/bookings/cancel", user=of if by is None else by, json=body)


def user_usage(api, user, start, end):
    return ok(api.get(f"/users/{user}/usage", params={"from": start, "to": end}))


def as_csv(api, resource, start=None, end=None, **params):
    params = {"from": start or at(0), "to": end or at(0, day=40), **params}
    return api.get(f"/resources/{resource['id']}/bookings.csv", params=params)


def rows_of(response):
    """The lines of a CSV answer as lists of values."""
    assert response.status_code == 200, response.text
    assert response.headers["Content-Type"].split(";")[0].strip() == "text/csv", response.headers["Content-Type"]
    return [row for row in csv.reader(io.StringIO(response.content.decode("utf-8"), newline="")) if row]


def no_overlaps(bookings):
    """Whether no two of the Bookings, given in order of start, overlap."""
    return all(earlier["end"] <= later["start"] for earlier, later in zip(bookings, bookings[1:]))
