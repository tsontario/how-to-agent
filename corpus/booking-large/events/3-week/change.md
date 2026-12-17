# Requirement change 3: opening hours by weekday

Many Resources are shut at weekends or keep shorter hours on some days, so a Resource can now have its own opening hours for each day of the week.

The service is already in use. Deliver this change as an update to the existing repository. Every Requirement of the Spec and of Requirement changes 1 and 2 still stands unless it is changed below.

## Domain model

- **Weekday**: one of `mon`, `tue`, `wed`, `thu`, `fri`, `sat` and `sun`. Every day falls on one.
- **Week**: a Resource's `week`. It is `null`, or it gives for each of the seven weekdays either `null`, when the Resource is closed all that day, or an `opens` and a `closes`, which are two times of day with `closes` later than `opens`.
- **Opening hours (changed)**: while a Resource's `week` is `null`, its opening hours are as before, and `opens` and `closes` hold for every day. While its `week` is not `null`, the opening hours of a day are what `week` gives for that day's weekday. The Resource keeps its `opens` and `closes`, but they play no part.

## Requirements

- **R-022 (changed)** On a Resource with opening hours, a Booking must lie within the opening hours of one day: its `start` is at or after the time the Resource opens on some day, and its `end` is at or before the time it closes on that same day. No Booking can lie in a day on which the Resource is closed all day. Creating a Booking, or changing its `start` or `end`, so that this is not so is refused with `outside_hours`. R-023, R-030, R-038, R-039, R-041, R-061, R-068, R-071, R-076, R-085 and R-090 follow the opening hours as they now are.
- **R-095 (new)** A client can give `week` when creating a Resource, and can replace it later. If it is not given at creation it is `null`, and if it is not given in a change it stays as it was. A `week` that is not as the domain model describes is refused with `invalid_hours`. Every Resource the service returns includes its `week`.
- **R-096 (new)** Replacing a Resource's `week` leaves existing Bookings as they are, even where they now lie outside the opening hours.
- **R-097 (new)** The update keeps existing data. Everything stored by the version before this change is still there afterwards, unchanged, and each of those Resources has a `week` of `null`.

`week` is a setting like any other for R-045 and R-089.

## Public interface

[`openapi.yaml`](openapi.yaml) replaces the earlier interface. It adds `week` to Resources and to what `PATCH /resources/{resource_id}` can change. No code is added, and `invalid_hours` now also answers for R-095.

A `week` that is neither `null` nor a JSON object is refused with `invalid_request`. Anything else wrong with it is refused with `invalid_hours`. `week` joins the settings of which a Resource change must name at least one.
