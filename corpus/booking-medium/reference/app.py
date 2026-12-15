"""Reference build of the Medium booking Spec.

It exists only to prove that the Acceptance checks are right: the checks must pass
against it, and must fail against each deliberately wrong variant selected with BUG.
It is never shown to a Design.

SPEC_VERSION=1 is the Spec as first handed over, 2 adds the buffer change and 3 adds managers.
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
from urllib.parse import parse_qs, unquote, urlparse

VERSION = int(os.environ.get("SPEC_VERSION", "3"))
BUG = os.environ.get("BUG", "")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "8080"))

INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
TIME_OF_DAY = re.compile(r"^([01]\d|2[0-3]):(00|15|30|45)$")
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
BUFFERS = (0, 15, 30, 45, 60)
SLOT = timedelta(minutes=15)
DAY = timedelta(days=1)
LOCK = threading.Lock()
KEYS_IN_MEMORY = {}

# Section 4 of the Spec: the order decides which code is given when several apply.
CODES = {
    "user_required": 401, "not_found": 404, "invalid_request": 400, "forbidden": 403, "already_cancelled": 409,
    "resource_retired": 409, "invalid_name": 422, "invalid_title": 422, "invalid_hours": 422, "invalid_limit": 422,
    "invalid_buffer": 422, "invalid_managers": 422, "invalid_repeat": 422, "invalid_time": 422,
    "invalid_interval": 422, "in_the_past": 422, "outside_hours": 422, "name_taken": 409, "conflict": 409,
    "limit_reached": 409,
}
ORDER = list(CODES)


class Refusal(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code
        self.status = CODES[code]


def columns_of(db, table):
    return [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]


def open_db():
    path = ":memory:" if BUG == "forget_on_restart" else os.path.join(DATA_DIR, "booking.db")
    db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    columns = columns_of(db, "resources")
    stored = 0 if not columns else 3 if "managers" in columns else 2 if "buffer_minutes" in columns else 1
    if BUG == "drop_data_on_upgrade" and 0 < stored < VERSION:
        for table in ("history", "used_keys", "bookings", "series", "resources"):
            db.execute(f"DROP TABLE IF EXISTS {table}")
    db.execute("CREATE TABLE IF NOT EXISTS resources (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,"
               " opens TEXT, closes TEXT, daily_limit INTEGER NOT NULL DEFAULT 0, retired INTEGER NOT NULL DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS series (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, user_id TEXT NOT NULL,"
               " repeats TEXT NOT NULL, count INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS bookings (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, user_id TEXT NOT NULL,"
               " title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, status TEXT NOT NULL, series_id TEXT, occurrence INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS history (n INTEGER PRIMARY KEY AUTOINCREMENT, booking_id TEXT NOT NULL,"
               " action TEXT NOT NULL, at TEXT NOT NULL, who TEXT NOT NULL, changes TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS used_keys (user_id TEXT NOT NULL, path TEXT NOT NULL, idem_key TEXT NOT NULL,"
               " target TEXT NOT NULL, PRIMARY KEY (user_id, path, idem_key))")
    columns = columns_of(db, "resources")
    if VERSION >= 2 and "buffer_minutes" not in columns:
        db.execute("ALTER TABLE resources ADD COLUMN buffer_minutes INTEGER NOT NULL DEFAULT 0")
    if VERSION >= 3 and "managers" not in columns:
        db.execute("ALTER TABLE resources ADD COLUMN managers TEXT NOT NULL DEFAULT '[]'")
    return db


DB = None


# Values

def now():
    return datetime.now(timezone.utc)


def parse_instant(value):
    if not isinstance(value, str) or not INSTANT.match(value):
        raise Refusal("invalid_time")
    try:
        return datetime.strptime(value, FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        raise Refusal("invalid_time")


def show(moment):
    return moment.strftime(FORMAT)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_whole(value, low, high):
    return float(value).is_integer() and low <= value <= high


def clean_text(value, limit, code):
    text = value.strip()
    if not 1 <= len(text) <= limit:
        raise Refusal(code)
    return text


def since_midnight(text, closing=False):
    if closing and text == "24:00":
        return DAY
    if not isinstance(text, str) or not TIME_OF_DAY.match(text):
        raise Refusal("invalid_hours")
    return timedelta(hours=int(text[:2]), minutes=int(text[3:]))


def check_hours(opens, closes):
    if opens is None and closes is None:
        return
    if opens is None or closes is None:
        raise Refusal("invalid_hours")
    if since_midnight(closes, closing=True) <= since_midnight(opens) and BUG != "hours_accept_reversed":
        raise Refusal("invalid_hours")


def check_limit(value):
    if not is_whole(value, 0, 50) and BUG != "limit_any_number":
        raise Refusal("invalid_limit")
    return int(value)


def check_buffer(value):
    if value not in BUFFERS:
        raise Refusal("invalid_buffer")
    return int(value)


def check_managers(value):
    distinct = len(set(value)) == len(value) or BUG == "managers_allow_duplicates"
    if len(value) > 20 or not distinct or any(not 1 <= len(m) <= 100 or m != m.strip() for m in value):
        raise Refusal("invalid_managers")
    return json.dumps(value)


def check_interval(start, end, past_matters=True):
    on_boundary = all(m.minute % 15 == 0 and m.second == 0 for m in (start, end))
    if not on_boundary or end <= start or end - start > timedelta(hours=8):
        raise Refusal("invalid_interval")
    if past_matters and start < now():
        raise Refusal("in_the_past")


def need_user(user):
    if user is None or not user.strip():
        raise Refusal("user_required")
    return user.strip()


def flag(query, name):
    value = query.get(name, ["false"])[0]
    if value not in ("true", "false"):
        raise Refusal("invalid_request")
    return value == "true"


def raw_window(query, first="from", second="to"):
    if first not in query or second not in query:
        raise Refusal("invalid_request")
    return query[first][0], query[second][0]


def check_window(raw, longest=None):
    start, end = parse_instant(raw[0]), parse_instant(raw[1])
    if end <= start or (longest and end - start > longest):
        raise Refusal("invalid_interval")
    return start, end


# Rows

def find(table, row_id):
    row = DB.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise Refusal("not_found")
    return row


def resource_json(row):
    out = {"id": row["id"], "name": row["name"], "opens": row["opens"], "closes": row["closes"],
           "daily_limit": row["daily_limit"], "retired": bool(row["retired"])}
    if VERSION >= 2:
        out["buffer_minutes"] = row["buffer_minutes"]
    if VERSION >= 3:
        out["managers"] = json.loads(row["managers"])
    return out


def booking_json(row):
    return {key: row[key] for key in ("id", "resource_id", "user_id", "title", "start", "end", "status", "series_id")}


def series_json(row):
    order = "start" if BUG == "series_order_by_start" else "occurrence"
    bookings = DB.execute(f"SELECT * FROM bookings WHERE series_id = ? ORDER BY {order}", (row["id"],)).fetchall()
    return {"id": row["id"], "resource_id": row["resource_id"], "user_id": row["user_id"], "repeat": row["repeats"],
            "count": row["count"], "bookings": [booking_json(booking) for booking in bookings]}


def managers_of(resource):
    return json.loads(resource["managers"]) if VERSION >= 3 else []


def record(booking_id, action, user, changes=None):
    DB.execute("INSERT INTO history (booking_id, action, at, who, changes) VALUES (?, ?, ?, ?, ?)",
               (booking_id, action, show(now()), user, json.dumps(changes or {})))


# The rules that decide whether a Booking can be placed

def buffer_of(resource):
    return timedelta(minutes=resource["buffer_minutes"]) if VERSION >= 2 else timedelta(0)


def within_hours(resource, start, end):
    if resource["opens"] is None:
        return True
    midnight = start.replace(hour=0, minute=0, second=0)
    opens, closes = midnight + since_midnight(resource["opens"]), midnight + since_midnight(resource["closes"], closing=True)
    if BUG == "hours_ignore_end":
        return opens <= start < closes
    return opens <= start and end <= closes


def has_conflict(resource, start, end, ignore_id=None, ignore_buffer=False):
    gap = timedelta(0) if ignore_buffer else buffer_of(resource)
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


def at_limit(resource, user, start, ignore_id=None):
    if not resource["daily_limit"]:
        return False
    statuses = ("active", "cancelled") if BUG == "limit_counts_cancelled" else ("active",)
    day = show(start)[:10]
    held = [row for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ? AND user_id = ?", (resource["id"], user))
            if row["status"] in statuses and row["start"][:10] == day and row["id"] != ignore_id]
    return len(held) >= resource["daily_limit"]


def first_in_order(codes):
    return min(codes, key=ORDER.index) if codes else None


def reasons_against(resource, user, start, end):
    """Why a new Booking with this interval would be refused, beyond the checks on the request itself."""
    reasons = set()
    if not within_hours(resource, start, end):
        reasons.add("outside_hours")
    if has_conflict(resource, start, end):
        reasons.add("conflict")
    if user is not None and at_limit(resource, user, start):
        reasons.add("limit_reached")
    return reasons


def insert_booking(resource_id, user, title, start, end, series_id=None, occurrence=None):
    booking_id = uuid.uuid4().hex
    DB.execute("INSERT INTO bookings VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)",
               (booking_id, resource_id, user, title, show(start), show(end), series_id, occurrence))
    record(booking_id, "created", user)
    return booking_id


# Repeated requests

def key_of(headers):
    return (headers.get("Idempotency-Key") or "").strip() or None


def created_before(user, path, key):
    if key is None or len(key) > 100:
        return None
    if BUG == "keys_in_memory":
        return KEYS_IN_MEMORY.get((user, path, key))
    if BUG == "idempotency_ignores_user":
        row = DB.execute("SELECT target FROM used_keys WHERE path = ? AND idem_key = ?", (path, key)).fetchone()
    else:
        row = DB.execute("SELECT target FROM used_keys WHERE user_id = ? AND path = ? AND idem_key = ?", (user, path, key)).fetchone()
    return row["target"] if row else None


def remember(user, path, key, target):
    if key is None:
        return
    if BUG == "keys_in_memory":
        KEYS_IN_MEMORY[(user, path, key)] = target
    else:
        DB.execute("INSERT OR IGNORE INTO used_keys VALUES (?, ?, ?, ?)", (user, path, key, target))


def let_others_in():
    LOCK.release()
    time.sleep(0.05)
    LOCK.acquire()


# Each handler runs with LOCK held, so a check followed by a write is one step.

def resource_settings(body, current=None):
    """Checks the settings a request names, in the order of section 4, and returns the columns to store."""
    names = ["opens", "closes", "daily_limit"] + (["buffer_minutes"] if VERSION >= 2 else []) + (["managers"] if VERSION >= 3 else [])
    given = {name: body[name] for name in names if name in body}
    for name in ("opens", "closes"):
        if name in given and given[name] is not None and not isinstance(given[name], str):
            raise Refusal("invalid_request")
    for name in ("daily_limit", "buffer_minutes"):
        if name in given and not is_number(given[name]):
            raise Refusal("invalid_request")
    if "managers" in given and not (isinstance(given["managers"], list) and all(isinstance(m, str) for m in given["managers"])):
        raise Refusal("invalid_request")
    if current is not None and not given:
        raise Refusal("invalid_request")
    return given


def checked_settings(given, current=None):
    out = {}
    if "opens" in given or "closes" in given:
        out["opens"] = given.get("opens", current["opens"] if current else None)
        out["closes"] = given.get("closes", current["closes"] if current else None)
        check_hours(out["opens"], out["closes"])
    if "daily_limit" in given:
        out["daily_limit"] = check_limit(given["daily_limit"])
    if "buffer_minutes" in given:
        out["buffer_minutes"] = check_buffer(given["buffer_minutes"])
    if "managers" in given:
        out["managers"] = check_managers(given["managers"])
    return out


def create_resource(body, **_):
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        raise Refusal("invalid_request")
    given = resource_settings(body)
    name = clean_text(body["name"], 100, "invalid_name")
    settings = checked_settings(given)
    if DB.execute("SELECT 1 FROM resources WHERE name_key = ?", (name.casefold(),)).fetchone():
        raise Refusal("name_taken")
    resource_id = uuid.uuid4().hex
    DB.execute("INSERT INTO resources (id, name, name_key) VALUES (?, ?, ?)", (resource_id, name, name.casefold()))
    for column, value in settings.items():
        DB.execute(f"UPDATE resources SET {column} = ? WHERE id = ?", (value, resource_id))
    return 201, resource_json(find("resources", resource_id))


def list_resources(query, **_):
    retired_too = flag(query, "include_retired") or BUG == "retired_listed"
    rows = [row for row in DB.execute("SELECT * FROM resources") if retired_too or not row["retired"]]
    return 200, [resource_json(row) for row in sorted(rows, key=lambda row: row["name_key"])]


def get_resource(resource_id, **_):
    return 200, resource_json(find("resources", resource_id))


def manager_or_open(resource, user):
    """Returns a check to run once the request's shape is known: section 4 puts forbidden after invalid_request."""
    managers = managers_of(resource)
    if managers:
        user = need_user(user)

    def check():
        if managers and user not in managers and BUG != "non_manager_changes":
            raise Refusal("forbidden")
    return check


def change_resource(resource_id, body, user, **_):
    resource = find("resources", resource_id)
    allowed = manager_or_open(resource, user)
    if not isinstance(body, dict):
        raise Refusal("invalid_request")
    given = resource_settings(body, current=resource)
    allowed()
    if resource["retired"]:
        raise Refusal("resource_retired")
    settings = checked_settings(given, current=resource)
    for column, value in settings.items():
        DB.execute(f"UPDATE resources SET {column} = ? WHERE id = ?", (value, resource_id))
    if BUG == "hours_change_cancels" and "opens" in settings:
        changed = find("resources", resource_id)
        for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ? AND status = 'active'", (resource_id,)).fetchall():
            if not within_hours(changed, parse_instant(row["start"]), parse_instant(row["end"])):
                DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (row["id"],))
    return 200, resource_json(find("resources", resource_id))


def retire_resource(resource_id, user, **_):
    resource = find("resources", resource_id)
    manager_or_open(resource, user)()
    if resource["retired"]:
        raise Refusal("resource_retired")
    DB.execute("UPDATE resources SET retired = 1 WHERE id = ?", (resource_id,))
    return 200, resource_json(find("resources", resource_id))


def start_creating(resource_id, body, user, headers, path, fields, numbers=()):
    """What creating a Booking and creating a Series share, up to the point where the title has been checked."""
    if BUG == "wrong_precedence" and isinstance(body, dict):
        parse_instant(body.get("start"))
    user = need_user(user)
    resource = find("resources", resource_id)
    key = key_of(headers)
    earlier = created_before(user, path, key)
    if earlier:
        return user, resource, key, earlier, None
    if not isinstance(body, dict) or not all(isinstance(body.get(name), str) for name in fields):
        raise Refusal("invalid_request")
    if not all(is_number(body.get(name)) for name in numbers):
        raise Refusal("invalid_request")
    if key is not None and len(key) > 100:
        raise Refusal("invalid_request")
    if resource["retired"] and BUG != "retired_still_books":
        raise Refusal("resource_retired")
    return user, resource, key, None, clean_text(body["title"], 200, "invalid_title")


def create_booking(resource_id, body, user, headers, path, **_):
    user, resource, key, earlier, title = start_creating(resource_id, body, user, headers, path, ("title", "start", "end"))
    if earlier:
        return 200, booking_json(find("bookings", earlier))
    start, end = parse_instant(body["start"]), parse_instant(body["end"])
    check_interval(start, end)
    reasons = reasons_against(resource, user, start, end)
    if reasons:
        raise Refusal(first_in_order(reasons))
    if BUG in ("race", "limit_race", "idempotency_race"):
        # Each of these looks again at everything except the one rule it gets wrong.
        let_others_in()
        earlier = None if BUG == "idempotency_race" else created_before(user, path, key)
        if earlier:
            return 200, booking_json(find("bookings", earlier))
        reasons = reasons_against(resource, user, start, end) - {{"race": "conflict", "limit_race": "limit_reached"}.get(BUG)}
        if reasons:
            raise Refusal(first_in_order(reasons))
    booking_id = insert_booking(resource_id, user, title, start, end)
    remember(user, path, key, booking_id)
    return 201, booking_json(find("bookings", booking_id))


def create_series(resource_id, body, user, headers, path, **_):
    user, resource, key, earlier, title = start_creating(resource_id, body, user, headers, path,
                                                         ("title", "start", "end", "repeat"), numbers=("count",))
    if earlier:
        return 200, series_json(find("series", earlier))
    if body["repeat"] not in ("daily", "weekly") or not is_whole(body["count"], 2, 30):
        raise Refusal("invalid_repeat")
    start, end = parse_instant(body["start"]), parse_instant(body["end"])
    check_interval(start, end)
    step = DAY if body["repeat"] == "daily" or BUG == "weekly_is_daily" else 7 * DAY
    times = [(start + n * step, end + n * step) for n in range(int(body["count"]))]
    series_id = uuid.uuid4().hex
    if BUG == "series_partial":
        for n, (a, b) in enumerate(times):
            reasons = reasons_against(resource, user, a, b)
            if reasons:
                raise Refusal(first_in_order(reasons))
            insert_booking(resource_id, user, title, a, b, series_id, n)
    else:
        reasons = set().union(*(reasons_against(resource, user, a, b) for a, b in times))
        if reasons:
            raise Refusal(first_in_order(reasons))
        if BUG == "series_race":
            let_others_in()
            earlier = created_before(user, path, key)
            if earlier:
                return 200, series_json(find("series", earlier))
        for n, (a, b) in enumerate(times):
            insert_booking(resource_id, user, title, a, b, series_id, n)
    DB.execute("INSERT INTO series VALUES (?, ?, ?, ?, ?)", (series_id, resource_id, user, body["repeat"], int(body["count"])))
    remember(user, path, key, series_id)
    return 201, series_json(find("series", series_id))


def get_series(series_id, **_):
    return 200, series_json(find("series", series_id))


def may_cancel(owner, resource_id, user, bug):
    if user == owner:
        return True
    return user in managers_of(find("resources", resource_id)) and BUG != bug


def cancel(booking_id, user):
    DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    record(booking_id, "cancelled", user)


def cancel_series(series_id, user, **_):
    user = need_user(user)
    series = find("series", series_id)
    if not may_cancel(series["user_id"], series["resource_id"], user, "manager_cannot_cancel_series") and BUG != "series_cancel_any_user":
        raise Refusal("forbidden")
    for row in DB.execute("SELECT * FROM bookings WHERE series_id = ? AND status = 'active'", (series_id,)).fetchall():
        if parse_instant(row["start"]) > now():
            if BUG == "history_skips_series_cancel":
                DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (row["id"],))
            else:
                cancel(row["id"], user)
    return 200, series_json(find("series", series_id))


def get_booking(booking_id, **_):
    return 200, booking_json(find("bookings", booking_id))


def get_history(booking_id, **_):
    find("bookings", booking_id)
    rows = DB.execute("SELECT * FROM history WHERE booking_id = ? ORDER BY n", (booking_id,))
    return 200, [{"action": row["action"], "at": row["at"], "by": row["who"], "changes": json.loads(row["changes"])} for row in rows]


def overlapping(rows, query):
    raw = raw_window(query)
    cancelled_too = flag(query, "include_cancelled")
    start, end = check_window(raw)
    found = [row for row in rows if (cancelled_too or row["status"] == "active")
             and parse_instant(row["start"]) < end and start < parse_instant(row["end"])]
    return 200, [booking_json(row) for row in sorted(found, key=lambda row: (row["start"], row["id"]))]


def list_bookings(resource_id, query, **_):
    find("resources", resource_id)
    return overlapping(DB.execute("SELECT * FROM bookings WHERE resource_id = ?", (resource_id,)).fetchall(), query)


def list_user_bookings(user_id, query, **_):
    if BUG == "user_bookings_active_only":
        query = {**query, "include_cancelled": ["false"]}
    return overlapping(DB.execute("SELECT * FROM bookings WHERE user_id = ?", (unquote(user_id),)).fetchall(), query)


def closed_times(resource, start, end):
    if resource["opens"] is None or BUG == "availability_ignores_hours":
        return []
    opens, closes = since_midnight(resource["opens"]), since_midnight(resource["closes"], closing=True)
    out, midnight = [], start.replace(hour=0, minute=0, second=0)
    while midnight < end:
        out += [(midnight, midnight + opens), (midnight + closes, midnight + DAY)]
        midnight += DAY
    return [(a, b) for a, b in out if a < b]


def availability(resource_id, query, **_):
    resource = find("resources", resource_id)
    start, end = check_window(raw_window(query), longest=timedelta(days=31))
    if resource["retired"]:
        return 200, []
    gap = buffer_of(resource)
    statuses = ("active", "cancelled") if BUG == "availability_counts_cancelled" else ("active",)
    busy = closed_times(resource, start, end)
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
    return 200, free_split(free) if BUG == "hours_split_at_midnight" else free


def free_split(free):
    """The hours_split_at_midnight bug: free time is cut at every midnight instead of being joined."""
    out = []
    for interval in free:
        a, b = parse_instant(interval["start"]), parse_instant(interval["end"])
        while a < b:
            cut = min(b, a.replace(hour=0, minute=0, second=0) + DAY)
            out.append({"start": show(a), "end": show(cut)})
            a = cut
    return out


def next_free(resource_id, query, **_):
    resource = find("resources", resource_id)
    if "after" not in query or "minutes" not in query or not re.fullmatch(r"\d+", query["minutes"][0]):
        raise Refusal("invalid_request")
    after, minutes = parse_instant(query["after"][0]), int(query["minutes"][0])
    if not 15 <= minutes <= 480 or minutes % 15:
        raise Refusal("invalid_interval")
    start = max(after, now())
    start += (datetime.min.replace(tzinfo=timezone.utc) - start) % SLOT
    while not resource["retired"] and start <= after + timedelta(days=31):
        end = start + timedelta(minutes=minutes)
        fits = within_hours(resource, start, end) or BUG == "next_free_ignores_hours"
        if fits and not has_conflict(resource, start, end, ignore_buffer=BUG == "next_free_ignores_buffer"):
            return 200, {"slot": {"start": show(start), "end": show(end)}}
        start += SLOT
    return 200, {"slot": None}


def free_resources(query, **_):
    start, end = (parse_instant(value) for value in raw_window(query, "start", "end"))
    check_interval(start, end, past_matters=False)
    rows = [row for row in DB.execute("SELECT * FROM resources")
            if (not row["retired"] or BUG == "free_resources_includes_retired")
            and within_hours(row, start, end) and not has_conflict(row, start, end)]
    return 200, [resource_json(row) for row in sorted(rows, key=lambda row: row["name_key"])]


def usage(resource_id, query, **_):
    find("resources", resource_id)
    start, end = check_window(raw_window(query), longest=timedelta(days=31))
    if any(moment.minute % 15 or moment.second for moment in (start, end)):
        raise Refusal("invalid_interval")
    total, by_user = {"booked_minutes": 0, "bookings": 0}, {}
    for row in DB.execute("SELECT * FROM bookings WHERE resource_id = ? AND status = 'active'", (resource_id,)):
        a, b = parse_instant(row["start"]), parse_instant(row["end"])
        if a < end and start < b:
            if BUG != "usage_not_clipped":
                a, b = max(a, start), min(b, end)
            for counts in (total, by_user.setdefault(row["user_id"], {"booked_minutes": 0, "bookings": 0})):
                counts["booked_minutes"] += int((b - a).total_seconds() // 60)
                counts["bookings"] += 1
    return 200, {**total, "by_user": by_user}


def change_booking(booking_id, body, user, **_):
    user = need_user(user)
    booking = find("bookings", booking_id)
    if not isinstance(body, dict) or not any(key in body for key in ("title", "start", "end")):
        raise Refusal("invalid_request")
    if not all(isinstance(body[key], str) for key in ("title", "start", "end") if key in body):
        raise Refusal("invalid_request")
    if booking["user_id"] != user and BUG != "no_owner_check":
        raise Refusal("forbidden")
    if booking["status"] == "cancelled":
        raise Refusal("already_cancelled")
    resource = find("resources", booking["resource_id"])
    moving = "start" in body or "end" in body
    if moving and resource["retired"] and BUG != "retired_still_books":
        raise Refusal("resource_retired")
    after = {"title": booking["title"], "start": booking["start"], "end": booking["end"]}
    if "title" in body:
        after["title"] = clean_text(body["title"], 200, "invalid_title")
    if moving:
        start, end = parse_instant(body.get("start", booking["start"])), parse_instant(body.get("end", booking["end"]))
        check_interval(start, end)
        reasons = set()
        if not within_hours(resource, start, end):
            reasons.add("outside_hours")
        if has_conflict(resource, start, end, ignore_id=booking_id):
            reasons.add("conflict")
        if show(start)[:10] != booking["start"][:10] and at_limit(resource, booking["user_id"], start, ignore_id=booking_id):
            reasons.add("limit_reached")
        if reasons:
            raise Refusal(first_in_order(reasons))
        after["start"], after["end"] = show(start), show(end)
    changes = {key: {"from": booking[key], "to": value} for key, value in after.items() if value != booking[key]}
    if changes or BUG == "history_logs_noop":
        DB.execute("UPDATE bookings SET title = ?, start = ?, end = ? WHERE id = ?", (after["title"], after["start"], after["end"], booking_id))
        record(booking_id, "changed", user, changes)
    return 200, booking_json(find("bookings", booking_id))


def cancel_booking(booking_id, user, **_):
    user = need_user(user)
    booking = find("bookings", booking_id)
    if not may_cancel(booking["user_id"], booking["resource_id"], user, "manager_cannot_cancel") and BUG != "no_owner_check":
        raise Refusal("forbidden")
    if booking["status"] == "cancelled":
        raise Refusal("already_cancelled")
    cancel(booking_id, user)
    if BUG == "series_cancel_one_cancels_all" and booking["series_id"]:
        DB.execute("UPDATE bookings SET status = 'cancelled' WHERE series_id = ?", (booking["series_id"],))
    return 200, booking_json(find("bookings", booking_id))


ONE = r"(?P<%s>[^/]+)"
ROUTES = [
    ("GET", r"/healthz", lambda **_: (200, {"status": "ok"})),
    ("POST", r"/resources", create_resource),
    ("GET", r"/resources", list_resources),
    ("GET", r"/free-resources", free_resources),
    ("GET", r"/resources/" + ONE % "resource_id", get_resource),
    ("PATCH", r"/resources/" + ONE % "resource_id", change_resource),
    ("POST", r"/resources/" + ONE % "resource_id" + "/retire", retire_resource),
    ("POST", r"/resources/" + ONE % "resource_id" + "/bookings", create_booking),
    ("GET", r"/resources/" + ONE % "resource_id" + "/bookings", list_bookings),
    ("POST", r"/resources/" + ONE % "resource_id" + "/series", create_series),
    ("GET", r"/resources/" + ONE % "resource_id" + "/availability", availability),
    ("GET", r"/resources/" + ONE % "resource_id" + "/next-free", next_free),
    ("GET", r"/resources/" + ONE % "resource_id" + "/usage", usage),
    ("GET", r"/bookings/" + ONE % "booking_id", get_booking),
    ("PATCH", r"/bookings/" + ONE % "booking_id", change_booking),
    ("POST", r"/bookings/" + ONE % "booking_id" + "/cancel", cancel_booking),
    ("GET", r"/bookings/" + ONE % "booking_id" + "/history", get_history),
    ("GET", r"/series/" + ONE % "series_id", get_series),
    ("POST", r"/series/" + ONE % "series_id" + "/cancel", cancel_series),
    ("GET", r"/users/" + ONE % "user_id" + "/bookings", list_user_bookings),
]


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
                        status, payload = handler(body=body, user=self.headers.get("X-User-Id"), headers=self.headers, path=url.path,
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
