"""Reference build of the booking Spec.

It exists only to prove that the Acceptance checks are right: the checks must pass
against it, and must fail against each deliberately wrong variant selected with BUG.
It is never shown to a Design.

SPEC_VERSION=1 is the Spec as first handed over. SPEC_VERSION=2 adds the buffer change.
"""

import json
import os
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VERSION = int(os.environ.get("SPEC_VERSION", "2"))
BUG = os.environ.get("BUG", "")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "8080"))

INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
BUFFERS = (0, 15, 30, 45, 60)
LOCK = threading.Lock()


class Refusal(Exception):
    STATUS = {
        "user_required": 401, "not_found": 404, "invalid_request": 400, "forbidden": 403,
        "already_cancelled": 409, "invalid_name": 422, "invalid_title": 422,
        "invalid_buffer": 422, "invalid_time": 422, "invalid_interval": 422,
        "in_the_past": 422, "name_taken": 409, "conflict": 409,
    }

    def __init__(self, code):
        super().__init__(code)
        self.code = code
        self.status = self.STATUS[code]


def open_db():
    path = ":memory:" if BUG == "forget_on_restart" else os.path.join(DATA_DIR, "booking.db")
    db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    columns = [row["name"] for row in db.execute("PRAGMA table_info(resources)")]
    if BUG == "drop_data_on_upgrade" and VERSION >= 2 and columns and "buffer_minutes" not in columns:
        db.execute("DROP TABLE bookings")
        db.execute("DROP TABLE resources")
    db.execute("CREATE TABLE IF NOT EXISTS resources (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS bookings (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, user_id TEXT NOT NULL,"
        " title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, status TEXT NOT NULL)"
    )
    if VERSION >= 2:
        columns = [row["name"] for row in db.execute("PRAGMA table_info(resources)")]
        if "buffer_minutes" not in columns:
            db.execute("ALTER TABLE resources ADD COLUMN buffer_minutes INTEGER NOT NULL DEFAULT 0")
    return db


DB = None


def parse_instant(value):
    if not isinstance(value, str) or not INSTANT.match(value):
        raise Refusal("invalid_time")
    try:
        return datetime.strptime(value, FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        raise Refusal("invalid_time")


def show(moment):
    return moment.strftime(FORMAT)


def resource_json(row):
    out = {"id": row["id"], "name": row["name"]}
    if VERSION >= 2:
        out["buffer_minutes"] = row["buffer_minutes"]
    return out


def booking_json(row):
    return {key: row[key] for key in ("id", "resource_id", "user_id", "title", "start", "end", "status")}


def find_resource(resource_id):
    row = DB.execute("SELECT * FROM resources WHERE id = ?", (resource_id,)).fetchone()
    if row is None:
        raise Refusal("not_found")
    return row


def find_booking(booking_id):
    row = DB.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if row is None:
        raise Refusal("not_found")
    return row


def buffer_of(resource):
    return timedelta(minutes=resource["buffer_minutes"]) if VERSION >= 2 else timedelta(0)


def clean_text(value, limit, code):
    text = value.strip()
    if not 1 <= len(text) <= limit:
        raise Refusal(code)
    return text


def check_buffer(value):
    if value not in BUFFERS:
        raise Refusal("invalid_buffer")
    return int(value)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_interval(start, end):
    on_boundary = all(m.minute % 15 == 0 and m.second == 0 for m in (start, end))
    if not on_boundary or end <= start or end - start > timedelta(hours=8):
        raise Refusal("invalid_interval")
    if start < datetime.now(timezone.utc):
        raise Refusal("in_the_past")


def has_conflict(resource, start, end, ignore_id=None):
    gap = buffer_of(resource)
    statuses = ("active", "cancelled") if BUG == "cancel_keeps_slot" else ("active",)
    for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ?", (resource["id"],)):
        if row["status"] not in statuses:
            continue
        if row["id"] == ignore_id and BUG != "self_conflict":
            continue
        a, b = parse_instant(row["start"]), parse_instant(row["end"])
        before = gap if BUG != "buffer_one_side" else timedelta(0)
        if BUG == "closed_interval":
            clash = start <= b + gap and a <= end + before
        else:
            clash = start < b + gap and a < end + before
        if clash:
            return True
    return False


# Each handler runs with LOCK held, so a check followed by a write is one step.

def create_resource(body, **_):
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        raise Refusal("invalid_request")
    buffer = 0
    if VERSION >= 2 and "buffer_minutes" in body:
        if not is_number(body["buffer_minutes"]):
            raise Refusal("invalid_request")
        buffer = body["buffer_minutes"]
    name = clean_text(body["name"], 100, "invalid_name")
    if VERSION >= 2:
        buffer = check_buffer(buffer)
    if DB.execute("SELECT 1 FROM resources WHERE name_key = ?", (name.casefold(),)).fetchone():
        raise Refusal("name_taken")
    resource_id = uuid.uuid4().hex
    if VERSION >= 2:
        DB.execute("INSERT INTO resources (id, name, name_key, buffer_minutes) VALUES (?, ?, ?, ?)",
                   (resource_id, name, name.casefold(), buffer))
    else:
        DB.execute("INSERT INTO resources (id, name, name_key) VALUES (?, ?, ?)", (resource_id, name, name.casefold()))
    return 201, resource_json(find_resource(resource_id))


def list_resources(**_):
    rows = DB.execute("SELECT * FROM resources").fetchall()
    return 200, [resource_json(row) for row in sorted(rows, key=lambda row: row["name_key"])]


def get_resource(resource_id, **_):
    return 200, resource_json(find_resource(resource_id))


def change_resource(resource_id, body, **_):
    find_resource(resource_id)
    if not isinstance(body, dict) or not is_number(body.get("buffer_minutes")):
        raise Refusal("invalid_request")
    buffer = check_buffer(body["buffer_minutes"])
    DB.execute("UPDATE resources SET buffer_minutes = ? WHERE id = ?", (buffer, resource_id))
    return 200, resource_json(find_resource(resource_id))


def need_user(user):
    if user is None or not user.strip():
        raise Refusal("user_required")
    return user.strip()


def create_booking(resource_id, body, user, **_):
    if BUG == "wrong_precedence" and isinstance(body, dict):
        parse_instant(body.get("start"))
    user = need_user(user)
    resource = find_resource(resource_id)
    if not isinstance(body, dict) or not all(isinstance(body.get(key), str) for key in ("title", "start", "end")):
        raise Refusal("invalid_request")
    title = clean_text(body["title"], 200, "invalid_title")
    start, end = parse_instant(body["start"]), parse_instant(body["end"])
    check_interval(start, end)
    if has_conflict(resource, start, end):
        raise Refusal("conflict")
    if BUG == "race":
        LOCK.release()
        time.sleep(0.05)
        LOCK.acquire()
    booking_id = uuid.uuid4().hex
    DB.execute("INSERT INTO bookings VALUES (?, ?, ?, ?, ?, ?, 'active')",
               (booking_id, resource_id, user, title, show(start), show(end)))
    return 201, booking_json(find_booking(booking_id))


def get_booking(booking_id, **_):
    return 200, booking_json(find_booking(booking_id))


def window(query, longest=None):
    if "from" not in query or "to" not in query:
        raise Refusal("invalid_request")
    return query["from"][0], query["to"][0], longest


def check_window(raw_from, raw_to, longest):
    start, end = parse_instant(raw_from), parse_instant(raw_to)
    if end <= start or (longest and end - start > longest):
        raise Refusal("invalid_interval")
    return start, end


def list_bookings(resource_id, query, **_):
    find_resource(resource_id)
    raw = window(query)
    cancelled_too = query.get("include_cancelled", ["false"])[0]
    if cancelled_too not in ("true", "false"):
        raise Refusal("invalid_request")
    start, end = check_window(*raw)
    rows = []
    for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ?", (resource_id,)):
        if row["status"] == "cancelled" and cancelled_too != "true":
            continue
        if parse_instant(row["start"]) < end and start < parse_instant(row["end"]):
            rows.append(row)
    return 200, [booking_json(row) for row in sorted(rows, key=lambda row: (row["start"], row["id"]))]


def availability(resource_id, query, **_):
    resource = find_resource(resource_id)
    start, end = check_window(*window(query, longest=timedelta(days=31)))
    gap = buffer_of(resource)
    statuses = ("active", "cancelled") if BUG == "availability_counts_cancelled" else ("active",)
    busy = []
    for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ?", (resource_id,)):
        if row["status"] in statuses:
            busy.append((parse_instant(row["start"]) - gap, parse_instant(row["end"]) + gap))
    free, cursor = [], start
    for a, b in sorted(busy):
        if b <= cursor or a >= end:
            continue
        if a > cursor:
            free.append({"start": show(cursor), "end": show(a)})
        cursor = max(cursor, b)
    if cursor < end:
        free.append({"start": show(cursor), "end": show(end)})
    return 200, free


def own_active_booking(booking_id, user):
    user = need_user(user)
    booking = find_booking(booking_id)
    return user, booking


def refuse_if_not_changeable(booking, user):
    if booking["user_id"] != user and BUG != "no_owner_check":
        raise Refusal("forbidden")
    if booking["status"] == "cancelled":
        raise Refusal("already_cancelled")


def change_booking(booking_id, body, user, **_):
    user, booking = own_active_booking(booking_id, user)
    if not isinstance(body, dict) or not any(key in body for key in ("title", "start", "end")):
        raise Refusal("invalid_request")
    if not all(isinstance(body[key], str) for key in ("title", "start", "end") if key in body):
        raise Refusal("invalid_request")
    refuse_if_not_changeable(booking, user)
    title = clean_text(body["title"], 200, "invalid_title") if "title" in body else booking["title"]
    start, end = booking["start"], booking["end"]
    if "start" in body or "end" in body:
        new_start = parse_instant(body.get("start", booking["start"]))
        new_end = parse_instant(body.get("end", booking["end"]))
        check_interval(new_start, new_end)
        if has_conflict(find_resource(booking["resource_id"]), new_start, new_end, ignore_id=booking_id):
            raise Refusal("conflict")
        start, end = show(new_start), show(new_end)
    DB.execute("UPDATE bookings SET title = ?, start = ?, end = ? WHERE id = ?", (title, start, end, booking_id))
    return 200, booking_json(find_booking(booking_id))


def cancel_booking(booking_id, user, **_):
    user, booking = own_active_booking(booking_id, user)
    refuse_if_not_changeable(booking, user)
    DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    return 200, booking_json(find_booking(booking_id))


ROUTES = [
    ("GET", r"/healthz", lambda **_: (200, {"status": "ok"})),
    ("POST", r"/resources", create_resource),
    ("GET", r"/resources", list_resources),
    ("GET", r"/resources/(?P<resource_id>[^/]+)", get_resource),
    ("POST", r"/resources/(?P<resource_id>[^/]+)/bookings", create_booking),
    ("GET", r"/resources/(?P<resource_id>[^/]+)/bookings", list_bookings),
    ("GET", r"/resources/(?P<resource_id>[^/]+)/availability", availability),
    ("GET", r"/bookings/(?P<booking_id>[^/]+)", get_booking),
    ("PATCH", r"/bookings/(?P<booking_id>[^/]+)", change_booking),
    ("POST", r"/bookings/(?P<booking_id>[^/]+)/cancel", cancel_booking),
]
if VERSION >= 2:
    ROUTES.append(("PATCH", r"/resources/(?P<resource_id>[^/]+)", change_resource))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = None
        for method, pattern, handler in ROUTES:
            match = re.fullmatch(pattern, url.path)
            if match and method == self.command:
                try:
                    with LOCK:
                        status, payload = handler(body=body, user=self.headers.get("X-User-Id"),
                                                  query=parse_qs(url.query, keep_blank_values=True), **match.groupdict())
                except Refusal as refusal:
                    status, payload = refusal.status, {"error": {"code": refusal.code, "message": refusal.code}}
                return self.answer(status, payload)
        self.answer(404, {"error": {"code": "not_found", "message": "no such path"}})

    do_GET = do_POST = do_PATCH = handle_request


if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    DB = open_db()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
