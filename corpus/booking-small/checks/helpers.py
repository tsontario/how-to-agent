"""Shared pieces for the Acceptance checks: an HTTP client, times, and the common assertions."""

import re
import uuid
from datetime import datetime, timedelta, timezone

import requests

FORMAT = "%Y-%m-%dT%H:%M:%SZ"
ID = re.compile(r"^[A-Za-z0-9_-]+$")
BOOKING_FIELDS = ("id", "resource_id", "user_id", "title", "start", "end", "status")
RESOURCE_FIELDS = ("id", "name", "buffer_minutes")

# Every check books around one day a month ahead, on a Resource of its own.
BASE = (datetime.now(timezone.utc) + timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)


def at(hour, minute=0, second=0, day=0):
    return (BASE + timedelta(days=day, hours=hour, minutes=minute, seconds=second)).strftime(FORMAT)


def slot_from_now(minutes):
    """A slot boundary: the one at or before now, moved by a number of minutes."""
    now = datetime.now(timezone.utc)
    floor = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
    return (floor + timedelta(minutes=minutes)).strftime(FORMAT)


def unique(label):
    """A name no other check uses. Letters, digits and spaces only, so every ordering rule agrees."""
    return f"{uuid.uuid4().hex[:12]} {label}"


# Checks compare only the fields the interface defines, so a build may return more.

def booking_view(body):
    return {key: body[key] for key in BOOKING_FIELDS}


def resource_view(body):
    return {key: body[key] for key in RESOURCE_FIELDS if key in body}


def interval_view(body):
    return {"start": body["start"], "end": body["end"]}


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


class Api:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")

    def call(self, method, path, user=None, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        if user is not None:
            headers["X-User-Id"] = user
        return requests.request(method, self.base_url + path, headers=headers, timeout=20, **kwargs)

    def get(self, path, **kwargs):
        return self.call("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.call("POST", path, **kwargs)

    def patch(self, path, **kwargs):
        return self.call("PATCH", path, **kwargs)

    # Shortcuts that must succeed.

    def resource(self, label="Room", **fields):
        return resource_view(ok(self.post("/resources", json={"name": unique(label), **fields}), 201))

    def see_resource(self, resource):
        return resource_view(ok(self.get(f"/resources/{resource['id']}")))

    def resources(self):
        return [resource_view(resource) for resource in ok(self.get("/resources"))]

    def booking(self, resource, start, end, user="ana", title="Planning"):
        body = {"title": title, "start": start, "end": end}
        return booking_view(ok(self.post(f"/resources/{resource['id']}/bookings", user=user, json=body), 201))

    def see_booking(self, booking):
        return booking_view(ok(self.get(f"/bookings/{booking['id']}")))

    def cancel(self, booking, user="ana"):
        return booking_view(ok(self.post(f"/bookings/{booking['id']}/cancel", user=user)))

    def bookings(self, resource, start, end, **params):
        params = {"from": start, "to": end, **params}
        return [booking_view(booking) for booking in ok(self.get(f"/resources/{resource['id']}/bookings", params=params))]

    def free(self, resource, start, end):
        params = {"from": start, "to": end}
        return [interval_view(free) for free in ok(self.get(f"/resources/{resource['id']}/availability", params=params))]


def refused(response, status, code):
    assert response.status_code == status, f"expected {status} {code}, got {response.status_code}: {response.text}"
    assert response.json()["error"]["code"] == code, response.text


def spans(*pairs):
    return [{"start": start, "end": end} for start, end in pairs]
