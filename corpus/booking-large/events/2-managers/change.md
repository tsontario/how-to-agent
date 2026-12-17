# Requirement change 2: managers

Some Resources need someone in charge, so a Resource can now name managers. Its managers control its settings and its Closures, and can cancel what is booked on it.

The service is already in use. Deliver this change as an update to the existing repository. Every Requirement of the Spec and of Requirement change 1 still stands unless it is changed below.

## Domain model

- **Manager**: a User named in a Resource's `managers`, a list of at most 20 User ids in which no id appears twice. Each id is 1 to 100 characters long and neither starts nor ends with whitespace. A User is a manager of a Resource when the User's id is in that list exactly.

## Requirements

- **R-013 (changed)** Only the User a Booking belongs to may change it. It may be cancelled by that User or by a manager of its Resource. Anyone else is refused with `forbidden`. A cancelled Booking can be neither changed nor cancelled again, and such a request is refused with `already_cancelled`.
- **R-015 (changed)** Creating, changing and cancelling a Booking are done for a User, and so are changing and retiring a Resource that has managers, adding a Closure to it and removing one of its Closures. If the `X-User-Id` header is missing, or is empty once leading and trailing whitespace is removed, the request is refused with `user_required`. Other requests need no User.
- **R-033 (changed)** A Series can be cancelled by the User it belongs to or by a manager of its Resource, and anyone else is refused with `forbidden`. Every active Booking of the Series whose `start` is later than now becomes cancelled, and its other Bookings stay as they are. The request succeeds even when it cancels nothing.
- **R-044 (new)** A client can give `managers` when creating a Resource, and can replace the list later. If it is not given at creation, the Resource has no managers. A list that is not as the domain model describes is refused with `invalid_managers`. Every Resource the service returns includes its `managers`, in the order they were given.
- **R-045 (new)** A Resource that has managers can be changed or retired, and can have a Closure added or removed, only by one of them, as the list stood before the request. A User who is not one of them is refused with `forbidden`. On a Resource with no managers anyone can do these things, with or without a User, as before.
- **R-046 (new)** The update keeps existing data. Everything stored by the version before this change is still there afterwards, unchanged, and each of those Resources has no managers.

When a manager cancels a Booking, its history (R-035) names the manager under `by`. Moving a Booking, handing it over, and giving a Series a new title or extending it stay with the User it belongs to. `managers` is a setting like any other for R-089.

## Public interface

[`openapi.yaml`](openapi.yaml) replaces the earlier interface. It adds `managers` to Resources and to what `PATCH /resources/{resource_id}` can change, and lets that request, `POST /resources/{resource_id}/retire`, `POST /resources/{resource_id}/closures` and `DELETE /closures/{closure_id}` carry `X-User-Id`.

One code is added, directly after `invalid_buffer`, and one row changes:

| Code | Status | Given when |
| - | - | - |
| `invalid_managers` | 422 | See R-044 |
| `forbidden` | 403 | The User may not do this. See R-013, R-033, R-045, R-073, R-076, R-078, R-084, R-085 and R-093 |

A `managers` that is not a JSON list of strings is refused with `invalid_request`. `managers` joins the settings of which a Resource change must name at least one.

## Out of scope

Section 6 of the Spec rules out roles. Managers are now wanted. User accounts and sign-in stay out of scope.
