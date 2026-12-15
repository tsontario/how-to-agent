"""Shared pieces for the Medium rung's own checks. The Small rung's checks and helpers apply here too."""

import threading
from concurrent.futures import ThreadPoolExecutor

from helpers import at, booking_view, ok, unique

SETTINGS = ("id", "name", "opens", "closes", "daily_limit", "retired")


def settings(body):
    return {key: body[key] for key in SETTINGS}


def full(booking):
    """A Booking with the field this rung adds."""
    return {**booking_view(booking), "series_id": booking["series_id"]}


def series_view(body):
    return {**{key: body[key] for key in ("id", "resource_id", "user_id", "repeat", "count")},
            "bookings": [full(booking) for booking in body["bookings"]]}


def room(api, label="Room", **fields):
    return ok(api.post("/resources", json={"name": unique(label), **fields}), 201)


def see(api, resource):
    return ok(api.get(f"/resources/{resource['id']}"))


def change(api, resource, user=None, **fields):
    return api.patch(f"/resources/{resource['id']}", user=user, json=fields)


def retire(api, resource, user=None):
    return api.post(f"/resources/{resource['id']}/retire", user=user)


def book(api, resource, start=None, end=None, user="ana", title="Planning", key=None):
    headers = {} if key is None else {"Idempotency-Key": key}
    body = {"title": title, "start": start or at(9), "end": end or at(10)}
    return api.post(f"/resources/{resource['id']}/bookings", user=user, json=body, headers=headers)


def repeat(api, resource, user="ana", key=None, **fields):
    headers = {} if key is None else {"Idempotency-Key": key}
    body = {"title": "Stand-up", "start": at(9), "end": at(10), "repeat": "daily", "count": 3, **fields}
    return api.post(f"/resources/{resource['id']}/series", user=user, json=body, headers=headers)


def move(api, booking, user="ana", **fields):
    return api.patch(f"/bookings/{booking['id']}", user=user, json=fields)


def history(api, booking):
    return ok(api.get(f"/bookings/{booking['id']}/history"))


def actions(api, booking):
    return [entry["action"] for entry in history(api, booking)]


def listed(api, resource, days=40, **params):
    """Every Booking on the Resource from the checks' base day on."""
    params = {"from": at(0), "to": at(0, day=days), **params}
    return [full(booking) for booking in ok(api.get(f"/resources/{resource['id']}/bookings", params=params))]


def next_free(api, resource, after, minutes):
    return ok(api.get(f"/resources/{resource['id']}/next-free", params={"after": after, "minutes": minutes}))["slot"]


def free_ids(api, start, end):
    return [resource["id"] for resource in ok(api.get("/free-resources", params={"start": start, "end": end}))]


def usage(api, resource, start, end):
    return ok(api.get(f"/resources/{resource['id']}/usage", params={"from": start, "to": end}))


def of_user(api, user, start=None, end=None, **params):
    params = {"from": start or at(0), "to": end or at(0, day=40), **params}
    return [full(booking) for booking in ok(api.get(f"/users/{user}/bookings", params=params))]


def someone(label="user"):
    """A User id no other check uses."""
    return unique(label).replace(" ", "-")


def together(calls):
    """Make every call at the same moment and return what each gave."""
    barrier = threading.Barrier(len(calls))

    def run(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))
