# Booking service (Medium)

## 1. Purpose

A service that lets the people in one organisation reserve shared resources, such as meeting rooms and equipment, so that no resource is ever held by two people at the same time. Its clients are other programs, which talk to it over HTTP.

## 2. Domain model

- **Resource**: something that can be reserved. It has an `id` and a `name`.
- **User**: the person a request is made for, identified only by the text in the `X-User-Id` request header. The service trusts that header and keeps no record of Users.
- **Booking**: a reservation of one Resource by one User for one interval. It has an `id`, `resource_id`, `user_id`, `title`, `start`, `end` and `status`.
- **Status**: `active` or `cancelled`. A Booking is created active. Cancelling is permanent.
- **Instant**: a moment in UTC, written exactly as `YYYY-MM-DDTHH:MM:SSZ`, for example `2027-03-01T09:00:00Z`. No other spelling is an instant.
- **Slot boundary**: an instant whose minutes are 00, 15, 30 or 45 and whose seconds are 00.
- **Interval**: the time from a `start` up to but not including an `end`. Two intervals overlap when each starts before the other ends, so an interval that ends at the instant another starts does not overlap it.
- **Now**: the service's own clock at the moment it handles a request.
- **Time of day**: a time written exactly as `HH:MM`, from `00:00` to `23:45`, whose minutes are 00, 15, 30 or 45. A closing time may also be `24:00`, the end of the day.
- **Day**: a calendar day in UTC, from `00:00:00Z` up to the next `00:00:00Z`.
- **Opening hours**: a Resource's `opens` and `closes`. Either both are `null`, and the Resource is always open, or both are times of day, and the Resource is open on every day from `opens` until `closes` and closed the rest of the time.
- **Daily limit**: a Resource's `daily_limit`, a whole number from 0 to 50. 0 means there is no limit.
- **Retired**: a Resource that takes no more Bookings. A Resource has a `retired`, which is `false` until the Resource is retired.
- **Series**: the Bookings created together by one request, the same interval repeated daily or weekly. It has an `id`, `resource_id`, `user_id`, `repeat`, `count` and its `bookings`. A Booking has a `series_id`, which is the id of its Series, or `null` when it was created on its own.
- **History**: what has happened to one Booking, as a list of entries, oldest first. An entry has an `action` (`created`, `changed` or `cancelled`), an `at` (now when it happened, with any fraction of a second dropped), a `by` (the User the request was made for) and `changes`.
- **Idempotency key**: the text of the optional `Idempotency-Key` request header, with leading and trailing whitespace removed. A header that is missing or then empty means no key.

Ids are chosen by the service. An id is a non-empty string of letters, digits, `-` and `_`, and is never used twice.

## 3. Requirements

### Resources

- **R-001** A client can create a Resource by giving a `name`. Leading and trailing whitespace is removed, and the name must then be 1 to 100 characters long. Otherwise the request is refused with `invalid_name`.
- **R-002** Resource names are unique, ignoring letter case. Creating a Resource with a name already in use is refused with `name_taken`.
- **R-003** A client can fetch one Resource by its id, and can list all Resources, ordered by name ignoring letter case.

### Creating Bookings

- **R-004** A User can create a Booking on a Resource by giving a `title`, a `start` and an `end`. Leading and trailing whitespace is removed from the title, which must then be 1 to 200 characters long, otherwise the request is refused with `invalid_title`. The new Booking is active and belongs to the User the request was made for.
- **R-005** `start` and `end` must each be an instant, otherwise the request is refused with `invalid_time`. Each must be a slot boundary, `end` must be later than `start`, and they must be no more than 8 hours apart, otherwise the request is refused with `invalid_interval`.
- **R-006** A Booking cannot begin in the past. If `start` is earlier than now, the request is refused with `in_the_past`.
- **R-007** A Resource never has two active Bookings whose intervals overlap. A Booking that would overlap an active Booking on the same Resource is refused with `conflict`. Bookings on different Resources never conflict.
- **R-008** R-007 holds when requests arrive at the same time. If several requests for overlapping intervals on one Resource are made together, exactly one of them succeeds.

### Reading Bookings

- **R-009** A client can fetch one Booking by its id, whatever its status.
- **R-010** A client can list the Bookings of a Resource that overlap a window given by `from` and `to`, ordered by `start`. Only active Bookings are listed unless the client asks for cancelled ones to be included. `from` and `to` must be instants, otherwise `invalid_time`, and `to` must be later than `from`, otherwise `invalid_interval`.

### Changing Bookings

- **R-011** The User a Booking belongs to can cancel it. Its status becomes `cancelled`, and from then on it no longer counts for R-007.
- **R-012** The User an active Booking belongs to can change its `title`, its `start`, its `end`, or any combination. Values that are not given stay as they were. A new title follows the rule in R-004. If `start` or `end` is given, the resulting interval must satisfy R-005, R-006 and R-007, where the Booking does not conflict with itself.
- **R-013** Only the User a Booking belongs to may change or cancel it. Anyone else is refused with `forbidden`. A cancelled Booking can be neither changed nor cancelled again, and such a request is refused with `already_cancelled`.

### Availability

- **R-014** A client can ask when a Resource is free within a window given by `from` and `to`. The answer is the parts of the window not covered by any active Booking, as the fewest possible intervals, in time order. A fully free window gives one interval equal to the window, and a fully booked one gives none. `from` and `to` must be instants, otherwise `invalid_time`. `to` must be later than `from` and no more than 31 days after it, otherwise `invalid_interval`.

### All requests

- **R-015** Creating, changing and cancelling a Booking are done for a User. If the `X-User-Id` header is missing, or is empty once leading and trailing whitespace is removed, the request is refused with `user_required`. Other requests need no User.
- **R-016** Every refused request is answered in the error format of section 4 with the code this Spec names, and changes nothing. A request about a Resource or Booking that does not exist is refused with `not_found`. A request that is not shaped as section 4 requires is refused with `invalid_request`. When more than one reason for refusal applies, the one listed first in section 4 is given.
- **R-017** Nothing is lost when the service stops and starts again. Every Resource and Booking is as it was before.

### Resource settings

- **R-021** A client can give `opens` and `closes` when creating a Resource, and can change either or both later. A value that is not given at creation is `null`, and one that is not given in a change stays as it was. The result must be either two `null`s or two times of day with `closes` later than `opens`, otherwise the request is refused with `invalid_hours`. Every Resource the service returns includes its `opens` and `closes`.
- **R-022** On a Resource with opening hours, a Booking must lie within the opening hours of one day: its `start` is at or after `opens` on some day, and its `end` is at or before `closes` on that same day. Creating a Booking, or changing its `start` or `end`, so that this is not so is refused with `outside_hours`.
- **R-023** Changing opening hours leaves existing Bookings as they are, even where they now lie outside the opening hours.
- **R-024** A client can give `daily_limit` when creating a Resource, and can change it later. If it is not given at creation, it is 0. A number that is not a whole number from 0 to 50 is refused with `invalid_limit`. Every Resource the service returns includes its `daily_limit`.
- **R-025** When a Resource's daily limit is above 0, a User who already has that many active Bookings on the Resource whose `start` falls on one day cannot add another to that day. Creating a Booking that starts on that day, or changing a Booking so that its `start` moves to that day from another day, is refused with `limit_reached`. Changing the limit leaves existing Bookings as they are.
- **R-026** R-025 holds when requests arrive at the same time. If a User with room for one more Booking on a day makes several requests together, for intervals on that day that do not overlap, exactly one of them succeeds.
- **R-027** A client can retire a Resource, and this is permanent. A retired Resource can still be fetched and keeps its name in use for R-002. The list in R-003 leaves out retired Resources unless the client asks for them to be included. Every Resource the service returns includes its `retired`.
- **R-028** On a retired Resource, creating a Booking or a Series, changing a Booking's `start` or `end`, changing the Resource and retiring it again are each refused with `resource_retired`. Its Bookings stay as they are, and each can still be read, cancelled and given a new title.

### Series

Creating or cancelling a Series creates or cancels Bookings, so it is done for a User as R-015 describes.

- **R-029** A User can create a Series on a Resource by giving what R-004 asks for together with a `repeat`, which is `daily` or `weekly`, and a `count`, which is a whole number from 2 to 30. Any other `repeat` or `count` is refused with `invalid_repeat`. The Series has `count` Bookings. The first has the `start` and `end` given, and each one after it is one day later than the one before when the Series is daily, or seven days later when it is weekly. All have the title given and belong to the User.
- **R-030** A Series is created whole or not at all. Each of its Bookings must pass R-005 to R-007, R-022 and R-025. If any would be refused, the request is refused and nothing is created. The code is chosen as R-016 says, from every reason that applies to any of its Bookings.
- **R-031** R-030 holds when requests arrive at the same time. Whatever else is requested at that moment, a Series is never left partly created, and R-007 and R-025 still hold.
- **R-032** A client can fetch a Series by its id. The answer gives its `repeat`, its `count` and its Bookings, first to last in the order of R-029, whatever their status and however they have been changed since. Every Booking the service returns includes its `series_id`.
- **R-033** The User a Series belongs to can cancel it, and anyone else is refused with `forbidden`. Every active Booking of the Series whose `start` is later than now becomes cancelled, and its other Bookings stay as they are. The request succeeds even when it cancels nothing.
- **R-034** In every other way a Booking in a Series is a Booking like any other. R-009 to R-013 apply to it alone, and changing or cancelling it leaves the rest of its Series as it was.

### History

- **R-035** Every Booking has a history, which a client can fetch. It begins with one `created` entry. A change that alters at least one of `title`, `start` and `end` adds one `changed` entry, whose `changes` names each altered field with its value before and after. A change that alters nothing adds no entry. Cancelling adds one `cancelled` entry, whether the Booking was cancelled on its own or with its Series. In `created` and `cancelled` entries `changes` is empty. A refused request adds nothing.

### Repeated requests

- **R-036** A request that creates a Booking or a Series may carry an idempotency key. If the same User has already created something with the same key through the same path, the service creates nothing more and answers 200 with what was created then, as it is now. This is decided after `user_required` and `not_found` and before any other reason for refusal, so the rest of a repeated request is not looked at. A refused request does not use up its key.
- **R-037** R-036 holds when requests arrive at the same time. If several identical requests with the same key are made together, and one of them alone would succeed, then exactly one answers 201 and each of the others answers 200 with the same Booking or Series.

### More ways to read

- **R-038** Availability (R-014) counts the time a Resource is closed as not free, and still gives the fewest possible intervals. For a retired Resource it gives none.
- **R-039** A client can ask for the next free slot of a Resource by giving an instant `after` and a length `minutes`, which is a multiple of 15 from 15 to 480. The answer is the earliest interval of that length that starts on a slot boundary, starts no earlier than `after` and no earlier than now, starts no more than 31 days after `after`, and on which a new Booking would be refused neither with `outside_hours` nor with `conflict`. The answer gives that interval as its `slot`. When there is no such interval, or the Resource is retired, the `slot` is `null`. An `after` that is not an instant is refused with `invalid_time`, and any other `minutes` with `invalid_interval`.
- **R-040** A client can list the Bookings that belong to a User, on every Resource, that overlap a window given by `from` and `to`, ordered by `start`. Bookings with the same `start` may come in any order. Cancelled Bookings and the window follow the rules of R-010. A User with no such Bookings gets an empty list.
- **R-041** A client can ask which Resources are free for an interval given by `start` and `end`, which must satisfy R-005. The answer is every Resource that is not retired and on which a new Booking with that interval would be refused neither with `outside_hours` nor with `conflict`, in the order of R-003.
- **R-042** A client can ask how much a Resource is used within a window given by `from` and `to`, under the rules R-014 gives for a window. Both must also be slot boundaries, otherwise the request is refused with `invalid_interval`. The answer gives `booked_minutes`, the number of minutes of the window covered by active Bookings, and `bookings`, the number of active Bookings that overlap the window. Under `by_user` it gives the same two numbers for each User who has at least one of those Bookings, keyed by User id.

### Everything is kept

- **R-043** R-017 covers everything in this Spec. After the service stops and starts again, every Resource's settings, every Series, every history and every idempotency key already used are as they were.

## 4. Public interface

The interface is defined exactly in [`openapi.yaml`](openapi.yaml). Requests and responses are JSON. Fields in a request body that the interface does not define are ignored.

Every refusal has this body, with the HTTP status shown below:

```json
{"error": {"code": "conflict", "message": "any human-readable text"}}
```

Codes, in the order that decides which one is given when several apply:

| Order | Code | Status | Given when |
| - | - | - | - |
| 1 | `user_required` | 401 | A User is needed and `X-User-Id` is missing or empty |
| 2 | `not_found` | 404 | The Resource, Booking or Series in the path does not exist |
| 3 | `invalid_request` | 400 | See below |
| 4 | `forbidden` | 403 | The Booking or Series belongs to another User |
| 5 | `already_cancelled` | 409 | The Booking is cancelled |
| 6 | `resource_retired` | 409 | See R-028 |
| 7 | `invalid_name`, `invalid_title` | 422 | See R-001 and R-004 |
| 8 | `invalid_hours` | 422 | See R-021 |
| 9 | `invalid_limit` | 422 | See R-024 |
| 10 | `invalid_repeat` | 422 | See R-029 |
| 11 | `invalid_time` | 422 | A value that must be an instant is not one |
| 12 | `invalid_interval` | 422 | See R-005, R-010, R-014, R-039 and R-042 |
| 13 | `in_the_past` | 422 | See R-006 |
| 14 | `outside_hours` | 422 | See R-022 |
| 15 | `name_taken`, `conflict` | 409 | See R-002 and R-007 |
| 16 | `limit_reached` | 409 | See R-025 |

A request is refused with `invalid_request` when:

- the body is not a JSON object, or a required field or query parameter is missing;
- a field has the wrong JSON type. `opens` and `closes` are each a string or `null`, and `daily_limit` and `count` are numbers;
- a Booking change names none of `title`, `start` and `end`, or a Resource change names none of `opens`, `closes` and `daily_limit`;
- `include_cancelled` or `include_retired` is neither `true` nor `false`, or `minutes` is not a whole number written in digits;
- the idempotency key is longer than 100 characters.

## 5. Constraints

- The service is written in Python 3.12. It may use any library that can be installed from PyPI when the image is built.
- All data is kept in SQLite. The service uses no other database or outside service, and needs no network access while running.
- The repository has a `Dockerfile` at its root. `docker build .` with no build arguments produces an image that, started with no arguments and no environment variables, serves HTTP on port 8080.
- `GET /healthz` answers 200 as soon as the service can handle requests, which must be within 30 seconds of starting.
- Everything the service needs to keep is stored under `/data`. When `/data` is empty the service starts with no Resources and no Bookings.
- The repository contains automated tests for the Requirements and a `README.md` that gives the one command that runs them.

## 6. Out of scope

Do not build any of these: user accounts, sign-in or roles; time zones other than UTC; renaming or deleting Resources; changing a Series as a whole, other than cancelling it; notifications; a user interface; paging of lists; rate limiting.
