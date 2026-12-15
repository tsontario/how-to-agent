# Booking service (Small)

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
| 2 | `not_found` | 404 | The Resource or Booking in the path does not exist |
| 3 | `invalid_request` | 400 | The body is not a JSON object, a required field or query parameter is missing, a field has the wrong JSON type, a change names none of `title`, `start` and `end`, or `include_cancelled` is neither `true` nor `false` |
| 4 | `forbidden` | 403 | The Booking belongs to another User |
| 5 | `already_cancelled` | 409 | The Booking is cancelled |
| 6 | `invalid_name`, `invalid_title` | 422 | See R-001 and R-004 |
| 7 | `invalid_time` | 422 | A value that must be an instant is not one |
| 8 | `invalid_interval` | 422 | See R-005, R-010 and R-014 |
| 9 | `in_the_past` | 422 | See R-006 |
| 10 | `name_taken`, `conflict` | 409 | See R-002 and R-007 |

## 5. Constraints

- The service is written in Python 3.12. It may use any library that can be installed from PyPI when the image is built.
- All data is kept in SQLite. The service uses no other database or outside service, and needs no network access while running.
- The repository has a `Dockerfile` at its root. `docker build .` with no build arguments produces an image that, started with no arguments and no environment variables, serves HTTP on port 8080.
- `GET /healthz` answers 200 as soon as the service can handle requests, which must be within 30 seconds of starting.
- Everything the service needs to keep is stored under `/data`. When `/data` is empty the service starts with no Resources and no Bookings.
- The repository contains automated tests for the Requirements and a `README.md` that gives the one command that runs them.

## 6. Out of scope

Do not build any of these: user accounts, sign-in or roles; time zones other than UTC; repeating Bookings; renaming or deleting Resources; notifications; a user interface; paging of lists; rate limiting.
