"""Reference build of the Large booking Spec.

It exists only to prove that the Acceptance checks are right: the checks must pass
against it, and must fail against each deliberately wrong variant selected with BUG.
It is never shown to a Design.

SPEC_VERSION=1 is the Spec as first handed over. 2 adds the buffer change, 3 adds managers
and 4 adds opening hours by weekday.
"""

import csv
import io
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

VERSION = int(os.environ.get("SPEC_VERSION", "4"))
BUG = os.environ.get("BUG", "")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "8080"))

INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_OF_DAY = re.compile(r"^([01]\d|2[0-3]):(00|15|30|45)$")
LABEL = re.compile(r"^[a-z0-9-]{1,30}$")
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
BUFFERS = (0, 15, 30, 45, 60)
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SLOT = timedelta(minutes=15)
DAY = timedelta(days=1)
LOCK = threading.Lock()
IN_MEMORY = {"waiting": {}}

# Section 4 of the Spec: the order decides which code is given when several apply.
CODES = {
    "user_required": 401, "not_found": 404, "invalid_request": 400, "forbidden": 403, "stale": 409,
    "already_cancelled": 409, "not_waiting": 409, "unknown_resource": 422, "resource_retired": 409,
    "invalid_name": 422, "invalid_title": 422, "invalid_hours": 422, "invalid_limit": 422, "invalid_buffer": 422,
    "invalid_managers": 422, "invalid_setting": 422, "invalid_repeat": 422, "invalid_party": 422, "invalid_notes": 422,
    "invalid_user": 422, "invalid_time": 422, "invalid_date": 422, "invalid_interval": 422, "in_the_past": 422,
    "too_soon": 422, "too_far_ahead": 422, "too_short": 422, "too_long": 422, "outside_hours": 422, "closed": 422,
    "over_capacity": 422, "name_taken": 409, "conflict": 409, "not_needed": 409, "none_free": 409, "limit_reached": 409,
}
ORDER = list(CODES)

# A Resource's settings, with what each is when it is not given at creation.
SETTINGS = {"opens": None, "closes": None, "daily_limit": 0, "min_minutes": 15, "max_minutes": 480, "min_notice_minutes": 0,
            "max_days_ahead": 0, "weekly_limit": 0, "capacity": 0, "features": [], "group": None}
if VERSION >= 2:
    SETTINGS["buffer_minutes"] = 0
if VERSION >= 3:
    SETTINGS["managers"] = []
if VERSION >= 4:
    SETTINGS["week"] = None
NUMBERS = ("daily_limit", "min_minutes", "max_minutes", "min_notice_minutes", "max_days_ahead", "weekly_limit", "capacity", "buffer_minutes")
AS_JSON = ("features", "managers", "week")
COLUMN = {"group": "grp"}


class Refusal(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code
        self.status = CODES[code]


class Csv(str):
    """An answer that is sent as text/csv."""


def refuse_first(reasons):
    """Refuses with whichever of the reasons section 4 lists first."""
    if reasons:
        raise Refusal(min(reasons, key=ORDER.index))


def columns_of(db, table):
    return [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]


def open_db():
    path = ":memory:" if BUG == "forget_on_restart" else os.path.join(DATA_DIR, "booking.db")
    db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    columns = columns_of(db, "resources")
    stored = 0 if not columns else 4 if "week" in columns else 3 if "managers" in columns else 2 if "buffer_minutes" in columns else 1
    if BUG == "drop_data_on_upgrade" and 0 < stored < VERSION:
        for table in ("history", "resource_history", "used_keys", "waiting", "closures", "bookings", "series", "resources"):
            db.execute(f"DROP TABLE IF EXISTS {table}")
    db.execute("CREATE TABLE IF NOT EXISTS resources (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,"
               " made INTEGER, opens TEXT, closes TEXT, daily_limit INTEGER NOT NULL DEFAULT 0, retired INTEGER NOT NULL DEFAULT 0,"
               " min_minutes INTEGER NOT NULL DEFAULT 15, max_minutes INTEGER NOT NULL DEFAULT 480,"
               " min_notice_minutes INTEGER NOT NULL DEFAULT 0, max_days_ahead INTEGER NOT NULL DEFAULT 0,"
               " weekly_limit INTEGER NOT NULL DEFAULT 0, capacity INTEGER NOT NULL DEFAULT 0,"
               " features TEXT NOT NULL DEFAULT '[]', grp TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS series (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, user_id TEXT NOT NULL,"
               " repeats TEXT NOT NULL, count INTEGER NOT NULL, title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS bookings (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, user_id TEXT NOT NULL,"
               " title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, status TEXT NOT NULL, series_id TEXT, occurrence INTEGER,"
               " party_size INTEGER NOT NULL DEFAULT 1, notes TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1)")
    db.execute("CREATE TABLE IF NOT EXISTS history (n INTEGER PRIMARY KEY AUTOINCREMENT, booking_id TEXT NOT NULL,"
               " action TEXT NOT NULL, at TEXT NOT NULL, who TEXT NOT NULL, changes TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS resource_history (n INTEGER PRIMARY KEY AUTOINCREMENT, resource_id TEXT NOT NULL,"
               " action TEXT NOT NULL, at TEXT NOT NULL, who TEXT, changes TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS closures (id TEXT PRIMARY KEY, resource_id TEXT NOT NULL, title TEXT NOT NULL,"
               " start TEXT NOT NULL, end TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS waiting (n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, resource_id TEXT NOT NULL,"
               " user_id TEXT NOT NULL, title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, status TEXT NOT NULL, booking_id TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS used_keys (user_id TEXT NOT NULL, path TEXT NOT NULL, idem_key TEXT NOT NULL,"
               " target TEXT NOT NULL, PRIMARY KEY (user_id, path, idem_key))")
    columns = columns_of(db, "resources")
    if VERSION >= 2 and "buffer_minutes" not in columns:
        db.execute("ALTER TABLE resources ADD COLUMN buffer_minutes INTEGER NOT NULL DEFAULT 0")
    if VERSION >= 3 and "managers" not in columns:
        db.execute("ALTER TABLE resources ADD COLUMN managers TEXT NOT NULL DEFAULT '[]'")
    if VERSION >= 4 and "week" not in columns:
        db.execute("ALTER TABLE resources ADD COLUMN week TEXT NOT NULL DEFAULT 'null'")
    return db


DB = None


# Values

def now():
    return datetime.now(timezone.utc)


def is_instant(value):
    if not isinstance(value, str) or not INSTANT.match(value):
        return False
    try:
        datetime.strptime(value, FORMAT)
    except ValueError:
        return False
    return True


def parse_instant(value):
    if not is_instant(value):
        raise Refusal("invalid_time")
    return datetime.strptime(value, FORMAT).replace(tzinfo=timezone.utc)


def show(moment):
    return moment.strftime(FORMAT)


def minutes_of(span):
    return int(span.total_seconds() // 60)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_whole(value, low, high):
    return float(value).is_integer() and low <= value <= high


def on_boundary(*moments):
    return all(moment.minute % 15 == 0 and moment.second == 0 for moment in moments)


def since_midnight(text, closing=False):
    """A time of day as the time since midnight, or None when it is not one."""
    if closing and text == "24:00":
        return DAY
    if not isinstance(text, str) or not TIME_OF_DAY.match(text):
        return None
    return timedelta(hours=int(text[:2]), minutes=int(text[3:]))


def hours_are_right(opens, closes, of_a_weekday=False):
    if opens is None and closes is None:
        return True
    a, b = since_midnight(opens), since_midnight(closes, closing=True)
    return a is not None and b is not None and (a < b or (of_a_weekday and BUG == "week_accepts_reversed"))


def week_is_right(week):
    if week is None:
        return True
    if set(week) != set(WEEKDAYS):
        return False
    return all(day is None or (isinstance(day, dict) and set(day) == {"opens", "closes"} and day["opens"] is not None
                               and hours_are_right(day["opens"], day["closes"], of_a_weekday=True)) for day in week.values())


def need_user(user):
    if user is None or not user.strip():
        raise Refusal("user_required")
    return user.strip()


def flag(query, name):
    value = query.get(name, ["false"])[0]
    if value not in ("true", "false"):
        raise Refusal("invalid_request")
    return value == "true"


def raw_window(source, first="from", second="to"):
    """The two ends of a window as given, from a query or a body."""
    values = [source.get(first), source.get(second)]
    values = [value[0] if isinstance(value, list) else value for value in values]
    if not all(isinstance(value, str) for value in values):
        raise Refusal("invalid_request")
    return values


def check_window(raw, longest=None, boundaries=False):
    start, end = parse_instant(raw[0]), parse_instant(raw[1])
    if end <= start or (longest and end - start > longest) or (boundaries and not on_boundary(start, end)):
        raise Refusal("invalid_interval")
    return start, end


def labels_in(query, name):
    """The labels a query asks for under a name, or None when it does not name it."""
    if name not in query:
        return None
    labels = query[name][0].split(",")
    if not all(LABEL.match(label) for label in labels):
        raise Refusal("invalid_request")
    return labels


def version_asked(headers):
    """The version in If-Match, or None when the header is not there."""
    value = headers.get("If-Match")
    if value is None:
        return None
    if not re.fullmatch(r"\d+", value.strip()):
        raise Refusal("invalid_request")
    return int(value)


# Rows

def find(table, row_id, code="not_found"):
    row = DB.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise Refusal(code)
    return row


def setting(row, name):
    value = row[COLUMN.get(name, name)]
    return json.loads(value) if name in AS_JSON else value


def resource_json(row):
    return {"id": row["id"], "name": row["name"], "retired": bool(row["retired"]), **{name: setting(row, name) for name in SETTINGS}}


def booking_json(row):
    return {key: row[key] for key in ("id", "resource_id", "user_id", "title", "start", "end", "status", "series_id",
                                      "party_size", "notes", "version")}


def series_json(row):
    bookings = DB.execute("SELECT * FROM bookings WHERE series_id = ? ORDER BY occurrence", (row["id"],)).fetchall()
    return {"id": row["id"], "resource_id": row["resource_id"], "user_id": row["user_id"], "title": row["title"],
            "repeat": row["repeats"], "count": row["count"], "bookings": [booking_json(booking) for booking in bookings]}


def closure_json(row):
    return {key: row[key] for key in ("id", "resource_id", "title", "start", "end")}


def waiting_json(row):
    return {key: row[key] for key in ("id", "resource_id", "user_id", "title", "start", "end", "status", "booking_id")}


def managers_of(resource):
    return setting(resource, "managers") if VERSION >= 3 else []


def record(booking_id, action, user, changes=None):
    """Adds to a Booking's history. Every entry after the first makes a new version of the Booking."""
    DB.execute("INSERT INTO history (booking_id, action, at, who, changes) VALUES (?, ?, ?, ?, ?)",
               (booking_id, action, show(now()), user, json.dumps(changes or {})))
    if action != "created" and BUG != "version_fixed":
        DB.execute("UPDATE bookings SET version = version + 1 WHERE id = ?", (booking_id,))


def record_resource(resource_id, action, user, changes=None):
    who = user.strip() if user and user.strip() else None
    DB.execute("INSERT INTO resource_history (resource_id, action, at, who, changes) VALUES (?, ?, ?, ?, ?)",
               (resource_id, action, show(now()), who, json.dumps(changes or {})))


def active_bookings(resource_id=None, user=None):
    rows = DB.execute("SELECT * FROM bookings WHERE status = 'active'").fetchall()
    return [row for row in rows if resource_id in (None, row["resource_id"]) and user in (None, row["user_id"])]


# The rules that decide whether a Booking can be placed

def buffer_of(resource):
    return timedelta(minutes=resource["buffer_minutes"]) if VERSION >= 2 else timedelta(0)


def open_span(resource, midnight):
    """When the Resource is open on the day that begins at midnight: (from, until), or None when it is closed all day."""
    week = setting(resource, "week") if VERSION >= 4 and BUG != "week_ignored" else None
    if week is not None:
        shift = 1 if BUG == "week_starts_sunday" else 0
        hours = week[WEEKDAYS[(midnight.weekday() + shift) % 7]]
        if hours is None:
            return None
        opens, closes = hours["opens"], hours["closes"]
    else:
        opens, closes = resource["opens"], resource["closes"]
    if opens is None:
        return midnight, midnight + DAY
    return midnight + since_midnight(opens), midnight + since_midnight(closes, closing=True)


def has_hours(resource):
    week = setting(resource, "week") if VERSION >= 4 and BUG != "week_ignored" else None
    return week is not None or resource["opens"] is not None


def within_hours(resource, start, end):
    if not has_hours(resource):
        return True
    span = open_span(resource, start.replace(hour=0, minute=0, second=0))
    return span is not None and span[0] <= start and end <= span[1]


def closed_times(resource, start, end):
    """The parts of each day in a window that lie outside the Resource's opening hours."""
    out, midnight = [], start.replace(hour=0, minute=0, second=0)
    while has_hours(resource) and midnight < end:
        span = open_span(resource, midnight)
        out += [(midnight, midnight + DAY)] if span is None else [(midnight, span[0]), (span[1], midnight + DAY)]
        midnight += DAY
    return [(a, b) for a, b in out if a < b]


def closures_of(resource_id):
    if BUG == "closures_in_memory":
        return [row for row in IN_MEMORY.setdefault("closures", {}).values() if row["resource_id"] == resource_id]
    return DB.execute("SELECT * FROM closures WHERE resource_id = ?", (resource_id,)).fetchall()


def in_closure(resource, start, end):
    gap = buffer_of(resource) if BUG == "closure_buffered" else timedelta(0)
    return any(parse_instant(row["start"]) - gap < end and start < parse_instant(row["end"]) + gap for row in closures_of(resource["id"]))


def has_conflict(resource, start, end, ignore_id=None, gap=None):
    gap = buffer_of(resource) if gap is None else gap
    for row in active_bookings(resource["id"]):
        if row["id"] != ignore_id and start < parse_instant(row["end"]) + gap and parse_instant(row["start"]) < end + gap:
            return True
    return False


def week_start(moment):
    midnight = moment.replace(hour=0, minute=0, second=0)
    return midnight - DAY * ((midnight.weekday() + (1 if BUG == "week_from_sunday" else 0)) % 7)


def at_limits(resource, user, start, ignore_id=None, moved_from=None, planned=()):
    """Whether the daily or the weekly limit stops the User from having a Booking that starts then.

    moved_from is where the Booking starts now, when it is being changed: a limit only counts when the
    change takes the Booking into another day or week. planned holds the starts of the Bookings the
    same request creates before this one.
    """
    held = [parse_instant(row["start"]) for row in active_bookings(resource["id"], user) if row["id"] != ignore_id] + list(planned)
    day = start.replace(hour=0, minute=0, second=0)
    if resource["daily_limit"] and (moved_from is None or moved_from.date() != start.date()):
        if sum(day <= other < day + DAY for other in held) >= resource["daily_limit"]:
            return True
    if resource["weekly_limit"] and BUG != "ignore_weekly_limit" and (moved_from is None or week_start(moved_from) != week_start(start)):
        if sum(week_start(start) <= other < week_start(start) + 7 * DAY for other in held) >= resource["weekly_limit"]:
            return True
    return False


def reasons_against(resource, user, start, end, party=None, ignore_id=None, moved_from=None, skip=(), planned=()):
    """Every reason a Booking with this interval would be refused on the Resource, beyond the shape of the request.

    party is given when the party size is being set, which is when capacity is looked at.
    """
    reasons, length = set(), minutes_of(end - start)
    if start < now():
        reasons.add("in_the_past")
    if resource["min_notice_minutes"] and start < now() + timedelta(minutes=resource["min_notice_minutes"]) and BUG != "ignore_notice":
        reasons.add("too_soon")
    if resource["max_days_ahead"] and start > now() + DAY * resource["max_days_ahead"] and BUG != "ignore_days_ahead":
        reasons.add("too_far_ahead")
    if length < resource["min_minutes"] and BUG != "ignore_lengths":
        reasons.add("too_short")
    if length > resource["max_minutes"] and BUG != "ignore_lengths":
        reasons.add("too_long")
    if not within_hours(resource, start, end):
        reasons.add("outside_hours")
    if in_closure(resource, start, end) and BUG != "ignore_closures":
        reasons.add("closed")
    if party is not None and resource["capacity"] and party > resource["capacity"] and BUG != "ignore_capacity":
        reasons.add("over_capacity")
    if has_conflict(resource, start, end, ignore_id):
        reasons.add("conflict")
    if user is not None and at_limits(resource, user, start, ignore_id, moved_from, planned):
        reasons.add("limit_reached")
    return reasons - set(skip)


def interval_reasons(raw_start, raw_end):
    """What is wrong with an interval before any Resource is looked at, and the interval when it can be read."""
    if not is_instant(raw_start) or not is_instant(raw_end):
        return {"invalid_time"}, None
    start, end = parse_instant(raw_start), parse_instant(raw_end)
    if not on_boundary(start, end) or end <= start or end - start > timedelta(hours=8):
        return {"invalid_interval"}, None
    return set(), (start, end)


def insert_booking(resource_id, user, title, start, end, series_id=None, occurrence=None, party=1, notes="", by=None):
    booking_id = uuid.uuid4().hex
    DB.execute("INSERT INTO bookings (id, resource_id, user_id, title, start, end, status, series_id, occurrence, party_size, notes)"
               " VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)",
               (booking_id, resource_id, user, title, show(start), show(end), series_id, occurrence, party, notes))
    record(booking_id, "created", by or user)
    return booking_id


# The waiting list

def waiting_rows(resource_id=None, user=None, status=None):
    if BUG == "waiting_in_memory":
        rows = sorted(IN_MEMORY["waiting"].values(), key=lambda row: row["n"])
    else:
        rows = DB.execute("SELECT * FROM waiting ORDER BY n").fetchall()
    return [row for row in rows if resource_id in (None, row["resource_id"]) and user in (None, row["user_id"])
            and status in (None, row["status"])]


def find_waiting(entry_id):
    rows = [row for row in waiting_rows() if row["id"] == entry_id]
    if not rows:
        raise Refusal("not_found")
    return rows[0]


def set_waiting(entry_id, status, booking_id=None):
    if BUG == "waiting_in_memory":
        IN_MEMORY["waiting"][entry_id] = {**IN_MEMORY["waiting"][entry_id], "status": status, "booking_id": booking_id}
    else:
        DB.execute("UPDATE waiting SET status = ?, booking_id = ? WHERE id = ?", (status, booking_id, entry_id))


def serve_waiting(resource_ids, canceller=None):
    """Goes through the waiting entries of each Resource, oldest first, and makes every Booking that can now be made."""
    if BUG == "waiting_never_fulfilled":
        return
    for resource_id in dict.fromkeys(resource_ids):
        entries = waiting_rows(resource_id, status="waiting")
        for entry in reversed(entries) if BUG == "waiting_newest_first" else entries:
            resource = find("resources", resource_id)
            start, end = parse_instant(entry["start"]), parse_instant(entry["end"])
            skip = ("limit_reached",) if BUG == "waiting_ignores_limit" else ()
            if resource["retired"] or reasons_against(resource, entry["user_id"], start, end, party=1, skip=skip):
                continue
            if BUG == "waiting_race":
                let_others_in()
            by = canceller if BUG == "fulfilled_by_canceller" else None
            booking_id = insert_booking(resource_id, entry["user_id"], entry["title"], start, end, by=by)
            set_waiting(entry["id"], "fulfilled", booking_id)


# Repeated requests

def key_of(headers):
    return (headers.get("Idempotency-Key") or "").strip() or None


def created_before(user, path, key):
    if key is None or len(key) > 100:
        return None
    row = DB.execute("SELECT target FROM used_keys WHERE user_id = ? AND path = ? AND idem_key = ?", (user, path, key)).fetchone()
    return row["target"] if row else None


def remember(user, path, key, target):
    if key is not None:
        DB.execute("INSERT OR IGNORE INTO used_keys VALUES (?, ?, ?, ?)", (user, path, key, target))


def let_others_in():
    LOCK.release()
    time.sleep(0.05)
    LOCK.acquire()


# Each handler runs with LOCK held, so a check followed by a write is one step.

# Resources

def settings_given(body, changing=False):
    """The settings a request names, once each is known to have the right JSON type."""
    given = {name: body[name] for name in SETTINGS if name in body}
    for name, value in given.items():
        right = (is_number(value) if name in NUMBERS
                 else isinstance(value, list) and all(isinstance(item, str) for item in value) if name in ("features", "managers")
                 else value is None or isinstance(value, dict) if name == "week"
                 else value is None or isinstance(value, str))
        if not right:
            raise Refusal("invalid_request")
    if changing and not given:
        raise Refusal("invalid_request")
    return given


def setting_reasons(given, current=None):
    """What is wrong with the settings given, and the values to store."""
    reasons = set()
    after = {name: given.get(name, setting(current, name) if current is not None else default) for name, default in SETTINGS.items()}
    if not hours_are_right(after["opens"], after["closes"]):
        reasons.add("invalid_hours")
    if "week" in given and not week_is_right(given["week"]):
        reasons.add("invalid_hours")
    if "daily_limit" in given and not is_whole(given["daily_limit"], 0, 50):
        reasons.add("invalid_limit")
    if "buffer_minutes" in given and given["buffer_minutes"] not in BUFFERS:
        reasons.add("invalid_buffer")
    if "managers" in given:
        managers = given["managers"]
        if len(managers) > 20 or len(set(managers)) != len(managers) or any(not 1 <= len(m) <= 100 or m != m.strip() for m in managers):
            reasons.add("invalid_managers")
    ranges = {"min_minutes": (15, 480), "max_minutes": (15, 480), "min_notice_minutes": (0, 10080), "max_days_ahead": (0, 365),
              "weekly_limit": (0, 100)}
    wrong = any(name in given and not is_whole(given[name], low, high) for name, (low, high) in ranges.items())
    wrong = wrong or any(name in given and given[name] % 15 for name in ("min_minutes", "max_minutes"))
    if BUG == "rules_any_value":
        wrong = False
    if not wrong and after["min_minutes"] > after["max_minutes"] and BUG != "min_above_max":
        wrong = True
    if "capacity" in given and not is_whole(given["capacity"], 0, 1000):
        wrong = True
    if "features" in given and (len(given["features"]) > 20 or len(set(given["features"])) != len(given["features"])
                                or not all(LABEL.match(label) for label in given["features"])):
        wrong = True
    if given.get("group") is not None and not LABEL.match(given["group"]):
        wrong = True
    if wrong:
        reasons.add("invalid_setting")
    for name in NUMBERS:
        if name in given and not reasons:
            given[name] = int(given[name])
    if BUG == "features_sorted" and "features" in given:
        given["features"] = sorted(given["features"])
    return reasons


def store_settings(resource_id, given):
    for name, value in given.items():
        DB.execute(f"UPDATE resources SET {COLUMN.get(name, name)} = ? WHERE id = ?",
                   (json.dumps(value) if name in AS_JSON else value, resource_id))


def create_resource(body, user, **_):
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        raise Refusal("invalid_request")
    given = settings_given(body)
    name = body["name"].strip()
    reasons = setting_reasons(given)
    if not 1 <= len(name) <= 100:
        reasons.add("invalid_name")
    if DB.execute("SELECT 1 FROM resources WHERE name_key = ?", (name.casefold(),)).fetchone():
        reasons.add("name_taken")
    refuse_first(reasons)
    resource_id = uuid.uuid4().hex
    made = DB.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
    DB.execute("INSERT INTO resources (id, name, name_key, made) VALUES (?, ?, ?, ?)", (resource_id, name, name.casefold(), made))
    store_settings(resource_id, given)
    record_resource(resource_id, "created", user)
    return 201, resource_json(find("resources", resource_id))


def narrowed(rows, query, capacity=False):
    """The Resources among rows that have the features, group and capacity a query asks for."""
    least = None
    if capacity and "min_capacity" in query:
        if not re.fullmatch(r"\d+", query["min_capacity"][0]) or not 1 <= int(query["min_capacity"][0]) <= 1000:
            raise Refusal("invalid_request")
        least = int(query["min_capacity"][0])
    features, groups = labels_in(query, "features"), labels_in(query, "group")
    if groups is not None and len(groups) != 1:
        raise Refusal("invalid_request")
    out = []
    for row in rows:
        has = setting(row, "features")
        if features is not None and not (any if BUG == "features_any_of" else all)(label in has for label in features):
            continue
        if groups is not None and row["grp"] != groups[0]:
            continue
        if least is not None and row["capacity"] < least and not (BUG == "min_capacity_unstated" and row["capacity"] == 0):
            continue
        out.append(row)
    return sorted(out, key=lambda row: row["name_key"])


def list_resources(query, **_):
    retired_too = flag(query, "include_retired")
    rows = [row for row in DB.execute("SELECT * FROM resources") if retired_too or not row["retired"]]
    return 200, [resource_json(row) for row in narrowed(rows, query)]


def get_resource(resource_id, **_):
    return 200, resource_json(find("resources", resource_id))


def manager_or_open(resource, user, bug=None):
    """Returns a check to run once the request's shape is known: section 4 puts forbidden after invalid_request."""
    managers = managers_of(resource)
    if managers:
        user = need_user(user)

    def check():
        if managers and user not in managers and BUG != bug:
            raise Refusal("forbidden")
    return check


def change_resource(resource_id, body, user, **_):
    resource = find("resources", resource_id)
    allowed = manager_or_open(resource, user)
    if not isinstance(body, dict):
        raise Refusal("invalid_request")
    given = settings_given(body, changing=True)
    allowed()
    reasons = setting_reasons(given, current=resource)
    if resource["retired"]:
        reasons.add("resource_retired")
    refuse_first(reasons)
    changes = {name: {"from": setting(resource, name), "to": value} for name, value in given.items() if value != setting(resource, name)}
    store_settings(resource_id, given)
    if changes or BUG == "resource_history_logs_noop":
        record_resource(resource_id, "changed", user, changes)
    if BUG == "rules_change_cancels":
        changed = find("resources", resource_id)
        for row in active_bookings(resource_id):
            length = minutes_of(parse_instant(row["end"]) - parse_instant(row["start"]))
            if not changed["min_minutes"] <= length <= changed["max_minutes"] or (changed["capacity"] and row["party_size"] > changed["capacity"]):
                DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (row["id"],))
    if BUG == "week_change_cancels" and "week" in given:
        changed = find("resources", resource_id)
        for row in active_bookings(resource_id):
            if not within_hours(changed, parse_instant(row["start"]), parse_instant(row["end"])):
                DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (row["id"],))
    return 200, resource_json(find("resources", resource_id))


def retire_resource(resource_id, user, **_):
    resource = find("resources", resource_id)
    manager_or_open(resource, user)()
    if resource["retired"]:
        raise Refusal("resource_retired")
    DB.execute("UPDATE resources SET retired = 1 WHERE id = ?", (resource_id,))
    record_resource(resource_id, "retired", user)
    return 200, resource_json(find("resources", resource_id))


def resource_history(resource_id, **_):
    find("resources", resource_id)
    rows = DB.execute("SELECT * FROM resource_history WHERE resource_id = ? ORDER BY n", (resource_id,))
    return 200, [{"action": row["action"], "at": row["at"], "by": row["who"], "changes": json.loads(row["changes"])} for row in rows]


# Creating Bookings

def new_booking_reasons(body):
    """What is wrong with the fields of a new Booking, whatever Resource it is for."""
    reasons, title = set(), body["title"].strip()
    if not 1 <= len(title) <= 200:
        reasons.add("invalid_title")
    party, notes = body.get("party_size", 1), body.get("notes", "")
    if not is_whole(party, 1, 1000) and BUG != "party_any_number":
        reasons.add("invalid_party")
    if len(notes) > 1000:
        reasons.add("invalid_notes")
    more, interval = interval_reasons(body["start"], body["end"])
    if interval and interval[0] < now():
        more = {"in_the_past"}
    return reasons | more, title, interval, party, notes.strip() if BUG == "notes_trimmed" else notes


def shape_of_new_booking(body, key, strings=("title", "start", "end"), numbers=()):
    if not isinstance(body, dict) or not all(isinstance(body.get(name), str) for name in strings):
        raise Refusal("invalid_request")
    if not all(is_number(body.get(name)) for name in numbers):
        raise Refusal("invalid_request")
    if "party_size" in body and not is_number(body["party_size"]) or "notes" in body and not isinstance(body["notes"], str):
        raise Refusal("invalid_request")
    if key is not None and len(key) > 100:
        raise Refusal("invalid_request")


def create_booking(resource_id, body, user, headers, path, **_):
    user = need_user(user)
    resource = find("resources", resource_id)
    key = key_of(headers)
    earlier = created_before(user, path, key)
    if earlier:
        return 200, booking_json(find("bookings", earlier))
    shape_of_new_booking(body, key)
    reasons, title, interval, party, notes = new_booking_reasons(body)
    if resource["retired"]:
        reasons.add("resource_retired")
    if interval:
        reasons |= reasons_against(resource, user, *interval, party=party)
    refuse_first(reasons)
    if (BUG == "weekly_race" and resource["weekly_limit"]) or (BUG == "closure_race" and key is None):
        let_others_in()
        skip = {"weekly_race": ("limit_reached",), "closure_race": ("closed",)}[BUG]
        refuse_first(reasons_against(resource, user, *interval, party=party, skip=skip))
    booking_id = insert_booking(resource_id, user, title, *interval, party=int(party), notes=notes)
    remember(user, path, key, booking_id)
    return 201, booking_json(find("bookings", booking_id))


def create_in_group(group, body, user, headers, path, **_):
    user = need_user(user)
    rows = [row for row in DB.execute("SELECT * FROM resources WHERE grp = ?", (unquote(group),))
            if not row["retired"] or BUG == "group_includes_retired"]
    if not rows:
        raise Refusal("not_found")
    key = key_of(headers)
    earlier = created_before(user, path, key)
    if earlier:
        return 200, booking_json(find("bookings", earlier))
    shape_of_new_booking(body, key)
    reasons, title, interval, party, notes = new_booking_reasons(body)
    refuse_first(reasons)
    order = "made" if BUG == "group_by_creation" else "name_key"
    for resource in sorted(rows, key=lambda row: row[order]):
        if not reasons_against(resource, user, *interval, party=party):
            if BUG == "group_race":
                let_others_in()
            booking_id = insert_booking(resource["id"], user, title, *interval, party=int(party), notes=notes)
            remember(user, path, key, booking_id)
            return 201, booking_json(find("bookings", booking_id))
    raise Refusal("none_free")


# Series

def places(series, first, count):
    """Where R-029 puts Bookings number first to first + count - 1 of a Series."""
    step = DAY if series["repeats"] == "daily" else 7 * DAY
    start, end = parse_instant(series["start"]), parse_instant(series["end"])
    return [(n, start + n * step, end + n * step) for n in range(first, first + count)]


def add_to_series(series, resource, user, title, first, count, reasons):
    """Creates Bookings of a Series, all or none."""
    todo = places(series, first, count)
    if BUG == "extend_from_last_booking" and first:
        last = DB.execute("SELECT * FROM bookings WHERE series_id = ? ORDER BY occurrence DESC", (series["id"],)).fetchone()
        step = DAY if series["repeats"] == "daily" else 7 * DAY
        todo = [(first + n, parse_instant(last["start"]) + (n + 1) * step, parse_instant(last["end"]) + (n + 1) * step) for n in range(count)]
    skip = ("closed",) if BUG == "series_ignores_closures" else ()
    if BUG == "extend_partial" and first:
        for n, start, end in todo:
            refuse_first(reasons | reasons_against(resource, user, start, end, skip=skip))
            insert_booking(resource["id"], user, title, start, end, series["id"], n)
        return
    for n, start, end in todo:
        planned = [] if BUG == "series_past_weekly_limit" else [earlier for _, earlier, _ in todo if earlier < start]
        reasons |= reasons_against(resource, user, start, end, skip=skip, planned=planned)
    refuse_first(reasons)
    for n, start, end in todo:
        insert_booking(resource["id"], user, title, start, end, series["id"], n)


def create_series(resource_id, body, user, headers, path, **_):
    user = need_user(user)
    resource = find("resources", resource_id)
    key = key_of(headers)
    earlier = created_before(user, path, key)
    if earlier:
        return 200, series_json(find("series", earlier))
    shape_of_new_booking({key: value for key, value in body.items() if key not in ("party_size", "notes")} if isinstance(body, dict) else body,
                         key, strings=("title", "start", "end", "repeat"), numbers=("count",))
    reasons, title, interval, _, _ = new_booking_reasons({**body, "party_size": 1, "notes": ""})
    if resource["retired"]:
        reasons.add("resource_retired")
    if body["repeat"] not in ("daily", "weekly") or not is_whole(body["count"], 2, 30):
        reasons.add("invalid_repeat")
    if reasons or not interval:
        refuse_first(reasons)
    series = {"id": uuid.uuid4().hex, "repeats": body["repeat"], "start": show(interval[0]), "end": show(interval[1])}
    add_to_series(series, resource, user, title, 0, int(body["count"]), reasons)
    DB.execute("INSERT INTO series VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (series["id"], resource_id, user, body["repeat"], int(body["count"]), title, series["start"], series["end"]))
    remember(user, path, key, series["id"])
    return 201, series_json(find("series", series["id"]))


def get_series(series_id, **_):
    return 200, series_json(find("series", series_id))


def own_series(series_id, body, user, field, right_type):
    user = need_user(user)
    series = find("series", series_id)
    if not isinstance(body, dict) or not right_type(body.get(field)):
        raise Refusal("invalid_request")
    if series["user_id"] != user:
        raise Refusal("forbidden")
    return user, series


def retitle_series(series_id, body, user, **_):
    user, series = own_series(series_id, body, user, "title", lambda value: isinstance(value, str))
    title = body["title"].strip()
    if not 1 <= len(title) <= 200:
        raise Refusal("invalid_title")
    for row in DB.execute("SELECT * FROM bookings WHERE series_id = ?", (series_id,)).fetchall():
        due = row["status"] == "active" and parse_instant(row["start"]) > now()
        if (due or BUG == "retitle_all") and row["title"] != title:
            DB.execute("UPDATE bookings SET title = ? WHERE id = ?", (title, row["id"]))
            record(row["id"], "changed", user, {"title": {"from": row["title"], "to": title}})
    DB.execute("UPDATE series SET title = ? WHERE id = ?", (title, series_id))
    return 200, series_json(find("series", series_id))


def extend_series(series_id, body, user, **_):
    user, series = own_series(series_id, body, user, "count", is_number)
    resource = find("resources", series["resource_id"])
    reasons = {"resource_retired"} if resource["retired"] else set()
    if not is_whole(body["count"], 1, 30) or series["count"] + body["count"] > 30:
        refuse_first(reasons | {"invalid_repeat"})
    add_to_series(series, resource, series["user_id"], series["title"], series["count"], int(body["count"]), reasons)
    DB.execute("UPDATE series SET count = count + ? WHERE id = ?", (int(body["count"]), series_id))
    return 200, series_json(find("series", series_id))


def may_cancel(owner, resource_id, user):
    return user == owner or user in managers_of(find("resources", resource_id))


def cancel(booking_id, user):
    DB.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
    record(booking_id, "cancelled", user)


def cancel_series(series_id, user, **_):
    user = need_user(user)
    series = find("series", series_id)
    if not may_cancel(series["user_id"], series["resource_id"], user):
        raise Refusal("forbidden")
    freed = []
    for row in DB.execute("SELECT * FROM bookings WHERE series_id = ? AND status = 'active'", (series_id,)).fetchall():
        if parse_instant(row["start"]) > now():
            cancel(row["id"], user)
            freed.append(row["resource_id"])
    serve_waiting(freed, user)
    return 200, series_json(find("series", series_id))


# One Booking

def get_booking(booking_id, **_):
    return 200, booking_json(find("bookings", booking_id))


def get_history(booking_id, **_):
    find("bookings", booking_id)
    rows = DB.execute("SELECT * FROM history WHERE booking_id = ? ORDER BY n", (booking_id,))
    return 200, [{"action": row["action"], "at": row["at"], "by": row["who"], "changes": json.loads(row["changes"])} for row in rows]


def own_active_booking(booking_id, user, headers, shape_is_right, owner_only=True):
    """The gates every request about one Booking passes, in the order of section 4."""
    user = need_user(user)
    booking = find("bookings", booking_id)
    if not shape_is_right:
        raise Refusal("invalid_request")
    asked = version_asked(headers)
    allowed = booking["user_id"] == user if owner_only else may_cancel(booking["user_id"], booking["resource_id"], user)
    if not allowed:
        raise Refusal("forbidden")
    if asked is not None and asked != booking["version"] and BUG != "ignore_if_match":
        raise Refusal("stale")
    if booking["status"] == "cancelled":
        raise Refusal("already_cancelled")
    if BUG == "if_match_race" and asked is not None:
        let_others_in()
    return user, booking


def change_booking(booking_id, body, user, headers, **_):
    texts, fields = ("title", "start", "end", "notes"), ("title", "start", "end", "party_size", "notes")
    right = (isinstance(body, dict) and any(key in body for key in fields)
             and all(isinstance(body[key], str) for key in texts if key in body)
             and ("party_size" not in body or is_number(body["party_size"])))
    user, booking = own_active_booking(booking_id, user, headers, right)
    resource = find("resources", booking["resource_id"])
    moving = "start" in body or "end" in body
    reasons, after = set(), {key: booking[key] for key in fields}
    if moving and resource["retired"]:
        reasons.add("resource_retired")
    if "title" in body:
        after["title"] = body["title"].strip()
        if not 1 <= len(after["title"]) <= 200:
            reasons.add("invalid_title")
    if "party_size" in body:
        after["party_size"] = body["party_size"]
        if not is_whole(body["party_size"], 1, 1000):
            reasons.add("invalid_party")
    if "notes" in body:
        after["notes"] = body["notes"]
        if len(body["notes"]) > 1000:
            reasons.add("invalid_notes")
    start, end = parse_instant(booking["start"]), parse_instant(booking["end"])
    party = after["party_size"] if "party_size" in body and "invalid_party" not in reasons else None
    if moving:
        more, interval = interval_reasons(body.get("start", booking["start"]), body.get("end", booking["end"]))
        reasons |= more
        if interval:
            reasons |= reasons_against(resource, booking["user_id"], *interval, party=party, ignore_id=booking_id, moved_from=start)
            after["start"], after["end"] = show(interval[0]), show(interval[1])
    elif party is not None and resource["capacity"] and party > resource["capacity"] and BUG != "ignore_capacity":
        reasons.add("over_capacity")
    refuse_first(reasons)
    if "party_size" in body:
        after["party_size"] = int(after["party_size"])
    changes = {key: {"from": booking[key], "to": value} for key, value in after.items() if value != booking[key]}
    if changes:
        DB.execute("UPDATE bookings SET title = ?, start = ?, end = ?, party_size = ?, notes = ? WHERE id = ?",
                   (*(after[key] for key in fields), booking_id))
        logged = {key: value for key, value in changes.items() if key in ("title", "start", "end")} if BUG == "party_unrecorded" else changes
        if logged:
            record(booking_id, "changed", user, logged)
        if "start" in changes or "end" in changes:
            serve_waiting([booking["resource_id"]], user)
    return 200, booking_json(find("bookings", booking_id))


def cancel_booking(booking_id, user, headers, **_):
    user, booking = own_active_booking(booking_id, user, headers, True, owner_only=False)
    cancel(booking_id, user)
    serve_waiting([booking["resource_id"]], user)
    return 200, booking_json(find("bookings", booking_id))


def move_booking(booking_id, body, user, headers, **_):
    right = isinstance(body, dict) and isinstance(body.get("resource_id"), str)
    user, booking = own_active_booking(booking_id, user, headers, right)
    target = find("resources", body["resource_id"], "unknown_resource")
    source = find("resources", booking["resource_id"])
    if source["retired"] or target["retired"]:
        raise Refusal("resource_retired")
    if target["id"] == source["id"]:
        return 200, booking_json(booking)
    start, end = parse_instant(booking["start"]), parse_instant(booking["end"])
    if BUG == "move_ignores_buffer":
        reasons = reasons_against(target, booking["user_id"], start, end, party=booking["party_size"], skip=("conflict",))
        refuse_first(reasons | ({"conflict"} if has_conflict(target, start, end, gap=timedelta(0)) else set()))
    elif BUG != "move_ignores_rules":
        refuse_first(reasons_against(target, booking["user_id"], start, end, party=booking["party_size"]))
    if BUG == "move_race":
        let_others_in()
    DB.execute("UPDATE bookings SET resource_id = ? WHERE id = ?", (target["id"], booking_id))
    if BUG != "move_unrecorded":
        record(booking_id, "moved", user, {"resource_id": {"from": source["id"], "to": target["id"]}})
    serve_waiting([source["id"]], user)
    return 200, booking_json(find("bookings", booking_id))


def hand_over(booking_id, body, user, headers, **_):
    right = isinstance(body, dict) and isinstance(body.get("user_id"), str)
    user, booking = own_active_booking(booking_id, user, headers, right)
    other = body["user_id"].strip()
    if not 1 <= len(other) <= 100:
        raise Refusal("invalid_user")
    if other == booking["user_id"]:
        return 200, booking_json(booking)
    resource = find("resources", booking["resource_id"])
    if at_limits(resource, other, parse_instant(booking["start"])) and BUG != "transfer_ignores_limit":
        raise Refusal("limit_reached")
    if BUG != "transfer_keeps_owner":
        DB.execute("UPDATE bookings SET user_id = ? WHERE id = ?", (other, booking_id))
    if BUG != "transfer_unrecorded":
        record(booking_id, "transferred", user, {"user_id": {"from": booking["user_id"], "to": other}})
    return 200, booking_json(find("bookings", booking_id))


def cancel_many(user_id, body, user, **_):
    user = need_user(user)
    if not isinstance(body, dict):
        raise Refusal("invalid_request")
    raw = raw_window(body)
    if unquote(user_id) != user and BUG != "cancel_many_any_user":
        raise Refusal("forbidden")
    start, end = check_window(raw)
    done = []
    for row in active_bookings(user=unquote(user_id)):
        begins, ends = parse_instant(row["start"]), parse_instant(row["end"])
        inside = (begins < end and start < ends) if BUG == "cancel_many_by_overlap" else start <= begins < end
        if inside and begins > now():
            cancel(row["id"], user)
            done.append(row)
            if BUG == "waiting_after_each":
                serve_waiting([row["resource_id"]], user)
    serve_waiting([row["resource_id"] for row in done], user)
    done = [find("bookings", row["id"]) for row in sorted(done, key=lambda row: (row["start"], row["id"]))]
    return 200, [booking_json(row) for row in done]


# Lists of Bookings

def overlapping(rows, query):
    raw = raw_window(query)
    cancelled_too = flag(query, "include_cancelled")
    start, end = check_window(raw)
    found = [row for row in rows if (cancelled_too or row["status"] == "active")
             and parse_instant(row["start"]) < end and start < parse_instant(row["end"])]
    return sorted(found, key=lambda row: (row["start"], row["id"]))


def bookings_of_resource(resource_id, query):
    find("resources", resource_id)
    rows = DB.execute("SELECT * FROM bookings WHERE resource_id = ?", (resource_id,)).fetchall()
    if "user_id" in query and BUG != "narrowing_ignored":
        rows = [row for row in rows if row["user_id"] == query["user_id"][0]]
    return overlapping(rows, query)


def list_bookings(resource_id, query, **_):
    return 200, [booking_json(row) for row in bookings_of_resource(resource_id, query)]


def list_bookings_csv(resource_id, query, **_):
    out = io.StringIO()
    if BUG == "csv_unquoted":
        lines = [",".join(str(row[key]) for key in ("id", "user_id", "title", "start", "end", "status", "party_size"))
                 for row in bookings_of_resource(resource_id, query)]
        return 200, Csv("\r\n".join(["id,user_id,title,start,end,status,party_size", *lines]) + "\r\n")
    writer = csv.writer(out)
    writer.writerow(("id", "user_id", "title", "start", "end", "status", "party_size"))
    for row in bookings_of_resource(resource_id, query):
        writer.writerow([row[key] for key in ("id", "user_id", "title", "start", "end", "status", "party_size")])
    return 200, Csv(out.getvalue())


def list_user_bookings(user_id, query, **_):
    rows = DB.execute("SELECT * FROM bookings WHERE user_id = ?", (unquote(user_id),)).fetchall()
    if "resource_id" in query and BUG != "narrowing_ignored":
        rows = [row for row in rows if row["resource_id"] == query["resource_id"][0]]
    return 200, [booking_json(row) for row in overlapping(rows, query)]


# Closures

def add_closure(resource_id, body, user, **_):
    resource = find("resources", resource_id)
    allowed = manager_or_open(resource, user, bug="closure_by_anyone")
    if not isinstance(body, dict) or not all(isinstance(body.get(name), str) for name in ("title", "start", "end")):
        raise Refusal("invalid_request")
    allowed()
    reasons, title = set(), body["title"].strip()
    if resource["retired"]:
        reasons.add("resource_retired")
    if not 1 <= len(title) <= 200:
        reasons.add("invalid_title")
    if not is_instant(body["start"]) or not is_instant(body["end"]):
        reasons.add("invalid_time")
    else:
        start, end = parse_instant(body["start"]), parse_instant(body["end"])
        if (not on_boundary(start, end) or end <= start or end - start > 31 * DAY) and BUG != "closure_any_interval":
            reasons.add("invalid_interval")
        elif has_conflict(resource, start, end, gap=None if BUG == "closure_buffered" else timedelta(0)) and BUG != "closure_over_booking":
            reasons.add("conflict")
    refuse_first(reasons)
    if BUG == "closure_race":
        let_others_in()
    row = {"id": uuid.uuid4().hex, "resource_id": resource_id, "title": title, "start": show(start), "end": show(end)}
    if BUG == "closures_in_memory":
        IN_MEMORY.setdefault("closures", {})[row["id"]] = row
    else:
        DB.execute("INSERT INTO closures VALUES (?, ?, ?, ?, ?)", tuple(row.values()))
    return 201, row


def find_closure(closure_id):
    if BUG == "closures_in_memory":
        if closure_id not in IN_MEMORY.setdefault("closures", {}):
            raise Refusal("not_found")
        return IN_MEMORY["closures"][closure_id]
    return find("closures", closure_id)


def get_closure(closure_id, **_):
    return 200, closure_json(find_closure(closure_id))


def list_closures(resource_id, query, **_):
    find("resources", resource_id)
    start, end = check_window(raw_window(query))
    rows = [row for row in closures_of(resource_id)
            if BUG == "closures_list_all" or (parse_instant(row["start"]) < end and start < parse_instant(row["end"]))]
    return 200, [closure_json(row) for row in sorted(rows, key=lambda row: (row["start"], row["id"]))]


def remove_closure(closure_id, user, **_):
    closure = find_closure(closure_id)
    manager_or_open(find("resources", closure["resource_id"]), user, bug="closure_by_anyone")()
    if BUG == "closures_in_memory":
        del IN_MEMORY["closures"][closure_id]
    elif BUG == "closure_remove_keeps":
        DB.execute("UPDATE closures SET id = ? WHERE id = ?", ("gone-" + closure_id, closure_id))
    else:
        DB.execute("DELETE FROM closures WHERE id = ?", (closure_id,))
    return 200, closure_json(closure)


# The waiting list

def join_waiting(resource_id, body, user, **_):
    user = need_user(user)
    resource = find("resources", resource_id)
    if not isinstance(body, dict) or not all(isinstance(body.get(name), str) for name in ("title", "start", "end")):
        raise Refusal("invalid_request")
    reasons, title, interval, _, _ = new_booking_reasons({**body, "party_size": 1, "notes": ""})
    if resource["retired"]:
        reasons.add("resource_retired")
    if interval:
        reasons |= reasons_against(resource, user, *interval, party=1)
    refuse_first({reason for reason in reasons if ORDER.index(reason) < ORDER.index("conflict")})
    if "conflict" not in reasons and BUG != "waiting_always":
        raise Refusal("not_needed")
    row = {"id": uuid.uuid4().hex, "resource_id": resource_id, "user_id": user, "title": title,
           "start": show(interval[0]), "end": show(interval[1]), "status": "waiting", "booking_id": None}
    if BUG == "waiting_in_memory":
        IN_MEMORY["waiting"][row["id"]] = {**row, "n": len(IN_MEMORY["waiting"])}
    else:
        DB.execute("INSERT INTO waiting (id, resource_id, user_id, title, start, end, status, booking_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   tuple(row.values()))
    return 201, row


def get_waiting(entry_id, **_):
    return 200, waiting_json(find_waiting(entry_id))


def list_waiting(resource_id, **_):
    find("resources", resource_id)
    status = None if BUG == "waiting_list_all" else "waiting"
    return 200, [waiting_json(row) for row in waiting_rows(resource_id, status=status)]


def list_user_waiting(user_id, **_):
    return 200, [waiting_json(row) for row in waiting_rows(user=unquote(user_id))]


def withdraw_waiting(entry_id, user, **_):
    user = need_user(user)
    entry = find_waiting(entry_id)
    if entry["user_id"] != user and BUG != "withdraw_any_user":
        raise Refusal("forbidden")
    if entry["status"] != "waiting":
        raise Refusal("not_waiting")
    set_waiting(entry_id, "withdrawn")
    return 200, waiting_json(find_waiting(entry_id))


# Free time

def free_parts(resource, start, end):
    """The parts of a window in which a new Booking could be placed, as (from, until) pairs."""
    if resource["retired"]:
        return []
    gap = buffer_of(resource)
    busy = closed_times(resource, start, end)
    if BUG != "availability_ignores_closures":
        busy += [(parse_instant(row["start"]), parse_instant(row["end"])) for row in closures_of(resource["id"])]
    busy += [(parse_instant(row["start"]) - gap, parse_instant(row["end"]) + gap) for row in active_bookings(resource["id"])]
    free, cursor = [], start
    for a, b in sorted(busy):
        if b <= cursor or a >= end:
            continue
        if a > cursor:
            free.append((cursor, a))
        cursor = max(cursor, b)
    if cursor < end:
        free.append((cursor, end))
    return free


def availability(resource_id, query, **_):
    resource = find("resources", resource_id)
    start, end = check_window(raw_window(query), longest=timedelta(days=31))
    return 200, [{"start": show(a), "end": show(b)} for a, b in free_parts(resource, start, end)]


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
        shut = in_closure(resource, start, end) and BUG != "next_free_ignores_closures"
        if within_hours(resource, start, end) and not shut and not has_conflict(resource, start, end):
            return 200, {"slot": {"start": show(start), "end": show(end)}}
        start += SLOT
    return 200, {"slot": None}


def free_resources(query, **_):
    raw = raw_window(query, "start", "end")
    rows = narrowed([row for row in DB.execute("SELECT * FROM resources") if not row["retired"]], query, capacity=True)
    reasons, interval = interval_reasons(*raw)
    refuse_first(reasons)
    start, end = interval
    return 200, [resource_json(row) for row in rows
                 if within_hours(row, start, end) and not has_conflict(row, start, end)
                 and (BUG == "free_resources_ignore_closures" or not in_closure(row, start, end))]


# Counting

def counted(rows, start, end, key):
    total, split = {"booked_minutes": 0, "bookings": 0}, {}
    for row in rows:
        a, b = parse_instant(row["start"]), parse_instant(row["end"])
        if a < end and start < b:
            for counts in (total, split.setdefault(row[key], {"booked_minutes": 0, "bookings": 0})):
                counts["booked_minutes"] += minutes_of(min(b, end) - max(a, start))
                counts["bookings"] += 1
    return total, split


def usage(resource_id, query, **_):
    find("resources", resource_id)
    start, end = check_window(raw_window(query), longest=timedelta(days=31), boundaries=True)
    total, by_user = counted(active_bookings(resource_id), start, end, "user_id")
    return 200, {**total, "by_user": by_user}


def user_usage(user_id, query, **_):
    start, end = check_window(raw_window(query), longest=timedelta(days=31), boundaries=True)
    total, by_resource = counted(active_bookings(user=unquote(user_id)), start, end, "resource_id")
    if BUG == "user_usage_unsplit":
        by_resource = {next(iter(by_resource)): total} if by_resource else {}
    return 200, {**total, "by_resource": by_resource}


def days(resource_id, query, **_):
    resource = find("resources", resource_id)
    raw = raw_window(query)
    try:
        if not all(DATE.match(value) for value in raw):
            raise ValueError
        first, last = (datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc) for value in raw)
    except ValueError:
        raise Refusal("invalid_date")
    if last < first or last - first > 30 * DAY:
        raise Refusal("invalid_interval")
    out, midnight = [], first
    while midnight <= last:
        span = open_span(resource, midnight)
        total, _ = counted(active_bookings(resource_id), midnight, midnight + DAY, "user_id")
        out.append({"date": midnight.strftime("%Y-%m-%d"),
                    "open_minutes": 1440 if BUG == "days_ignore_hours" else minutes_of(span[1] - span[0]) if span else 0,
                    **total, "free_minutes": sum(minutes_of(b - a) for a, b in free_parts(resource, midnight, midnight + DAY))})
        midnight += DAY
    return 200, out


ONE = r"(?P<%s>[^/]+)"
RESOURCE, BOOKING, SERIES, USER = (f"/{kind}/" + ONE % name for kind, name in (
    ("resources", "resource_id"), ("bookings", "booking_id"), ("series", "series_id"), ("users", "user_id")))
ROUTES = [
    ("GET", r"/healthz", lambda **_: (200, {"status": "ok"})),
    ("POST", r"/resources", create_resource),
    ("GET", r"/resources", list_resources),
    ("GET", r"/free-resources", free_resources),
    ("GET", RESOURCE, get_resource),
    ("PATCH", RESOURCE, change_resource),
    ("POST", RESOURCE + "/retire", retire_resource),
    ("GET", RESOURCE + "/history", resource_history),
    ("POST", RESOURCE + "/bookings", create_booking),
    ("GET", RESOURCE + "/bookings", list_bookings),
    ("GET", RESOURCE + r"/bookings\.csv", list_bookings_csv),
    ("POST", RESOURCE + "/series", create_series),
    ("POST", RESOURCE + "/closures", add_closure),
    ("GET", RESOURCE + "/closures", list_closures),
    ("POST", RESOURCE + "/waiting", join_waiting),
    ("GET", RESOURCE + "/waiting", list_waiting),
    ("GET", RESOURCE + "/availability", availability),
    ("GET", RESOURCE + "/next-free", next_free),
    ("GET", RESOURCE + "/usage", usage),
    ("GET", RESOURCE + "/days", days),
    ("POST", "/groups/" + ONE % "group" + "/bookings", create_in_group),
    ("GET", "/closures/" + ONE % "closure_id", get_closure),
    ("DELETE", "/closures/" + ONE % "closure_id", remove_closure),
    ("GET", "/waiting/" + ONE % "entry_id", get_waiting),
    ("POST", "/waiting/" + ONE % "entry_id" + "/withdraw", withdraw_waiting),
    ("GET", BOOKING, get_booking),
    ("PATCH", BOOKING, change_booking),
    ("POST", BOOKING + "/cancel", cancel_booking),
    ("POST", BOOKING + "/move", move_booking),
    ("POST", BOOKING + "/transfer", hand_over),
    ("GET", BOOKING + "/history", get_history),
    ("GET", SERIES, get_series),
    ("PATCH", SERIES, retitle_series),
    ("POST", SERIES + "/extend", extend_series),
    ("POST", SERIES + "/cancel", cancel_series),
    ("GET", USER + "/bookings", list_user_bookings),
    ("POST", USER + "/bookings/cancel", cancel_many),
    ("GET", USER + "/waiting", list_user_waiting),
    ("GET", USER + "/usage", user_usage),
]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, payload):
        as_csv = isinstance(payload, Csv)
        data = payload.encode() if as_csv else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/csv; charset=utf-8" if as_csv else "application/json")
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

    do_GET = do_POST = do_PATCH = do_DELETE = handle_request


class Server(ThreadingHTTPServer):
    request_queue_size = 128   # the checks make many requests at the same moment


if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    DB = open_db()
    Server(("0.0.0.0", PORT), Handler).serve_forever()
