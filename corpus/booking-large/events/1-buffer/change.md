# Requirement change 1: buffer time between Bookings

Rooms need to be reset between meetings, so each Resource now carries a buffer that keeps its Bookings apart.

The service is already in use. Deliver this change as an update to the existing repository. Every Requirement of the Spec still stands unless it is changed below.

## Domain model

- **Buffer**: the number of minutes that must separate any two active Bookings on a Resource. A Resource has a `buffer_minutes`, which is 0, 15, 30, 45 or 60.

## Requirements

- **R-007 (changed)** A Resource never has two active Bookings with less than its buffer between them. A Booking with interval `start` to `end` conflicts with an active Booking on the same Resource with interval `a` to `b` when `start` is earlier than `b` plus the buffer and `a` is earlier than `end` plus the buffer. Such a Booking is refused with `conflict`. With a buffer of 0 this is the rule as it was. R-008, R-012, R-029 to R-031, R-039, R-041, R-061, R-070, R-071, R-076, R-080 and R-085 apply the changed rule.
- **R-014 (changed)** Availability gives the parts of the window in which a new Booking could be placed: the window less every active Booking, each widened by the buffer on both sides. Closed time and Closures are left out as R-038 and R-068 say, and are not widened.
- **R-018 (new)** A client can give `buffer_minutes` when creating a Resource. If it is not given, the buffer is 0. A number other than 0, 15, 30, 45 or 60 is refused with `invalid_buffer`. Every Resource the service returns includes its `buffer_minutes`.
- **R-019 (new)** A client can change a Resource's `buffer_minutes`, under the rule in R-018. The new buffer applies to Bookings created or changed afterwards. Existing Bookings stay as they are, even where they are now closer together than the buffer.
- **R-020 (new)** The update keeps existing data. Every Resource and Booking stored by the version before this change is still there afterwards, unchanged, and each of those Resources has a buffer of 0. The same holds for everything else R-043 and R-094 list.

A Closure needs no buffer, so R-064 and R-065 stay as they are. `buffer_minutes` is a setting like any other for R-089.

## Public interface

[`openapi.yaml`](openapi.yaml) replaces the earlier interface. It adds `buffer_minutes` to Resources and to what `PATCH /resources/{resource_id}` can change.

One code is added, directly after `invalid_limit`:

| Code | Status | Given when |
| - | - | - |
| `invalid_buffer` | 422 | See R-018 |

A `buffer_minutes` that is not a JSON number is refused with `invalid_request`. `buffer_minutes` joins the settings of which a Resource change must name at least one.
