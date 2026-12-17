# Booking service (Large)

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
- **Booking rules**: five settings of a Resource. `min_minutes` and `max_minutes` are the shortest and the longest a Booking on it may be, each a multiple of 15 from 15 to 480. `min_notice_minutes` is how long before its `start` a Booking must be made, a whole number from 0 to 10080. `max_days_ahead` is how far ahead a Booking may start, a whole number from 0 to 365, where 0 means any distance. `weekly_limit` is a whole number from 0 to 100, where 0 means there is no limit.
- **Week**: seven days, from a Monday at `00:00:00Z` up to the next.
- **Label**: text of 1 to 30 characters, each a lowercase letter from `a` to `z`, a digit or `-`.
- **Capacity**: a Resource's `capacity`, the number of people it holds, a whole number from 0 to 1000. 0 means it is not stated.
- **Features**: a Resource's `features`, a list of at most 20 labels in which none appears twice.
- **Group**: a Resource's `group`, a label, or `null` when the Resource is in no group.
- **Party size**: a Booking's `party_size`, the number of people it is for, a whole number from 1 to 1000.
- **Notes**: a Booking's `notes`, any text of at most 1000 characters, kept exactly as given.
- **Version**: a Booking's `version`, a whole number. It is 1 when the Booking is created and grows by one with every entry added to its history after that.
- **Closure**: an interval in which a Resource takes no Bookings, for example for repairs. It has an `id`, `resource_id`, `title`, `start` and `end`.
- **Waiting entry**: a User's wish for a Booking that another Booking is in the way of. It has an `id`, `resource_id`, `user_id`, `title`, `start`, `end`, a `status` (`waiting`, `fulfilled` or `withdrawn`) and a `booking_id`, which is `null` until the entry is fulfilled.
- **Date**: a day written exactly as `YYYY-MM-DD`, for example `2027-03-01`.
- **Resource history**: what has happened to one Resource, as a list of entries shaped like those of a Booking's history, with the actions `created`, `changed` and `retired`.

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

### Booking rules

- **R-047** A client can give `min_minutes`, `max_minutes`, `min_notice_minutes`, `max_days_ahead` and `weekly_limit` when creating a Resource, and can change any of them later. One that is not given at creation is 15, 480, 0, 0 and 0, in that order, and one that is not given in a change stays as it was. A value that is not as the domain model describes, or a result in which `min_minutes` is greater than `max_minutes`, is refused with `invalid_setting`. Every Resource the service returns includes all five.
- **R-048** A Booking can be no shorter than its Resource's `min_minutes` and no longer than its `max_minutes`. Creating a Booking, or changing its `start` or `end`, so that it is shorter is refused with `too_short`, and so that it is longer with `too_long`.
- **R-049** When a Resource's `min_notice_minutes` is above 0, a Booking on it must start at least that many minutes after now. Creating a Booking, or changing its `start` or `end`, so that it starts sooner is refused with `too_soon`.
- **R-050** When a Resource's `max_days_ahead` is above 0, a Booking on it must start no later than that many days after now, a day here being 24 hours. Creating a Booking, or changing its `start` or `end`, so that it starts later is refused with `too_far_ahead`.
- **R-051** When a Resource's weekly limit is above 0, a User who already has that many active Bookings on the Resource whose `start` falls in one week cannot add another to that week. Creating a Booking that starts in that week, or changing a Booking so that its `start` moves to that week from another week, is refused with `limit_reached`.
- **R-052** R-051 holds when requests arrive at the same time, as R-026 says for the daily limit.
- **R-053** Changing a Resource's Booking rules leaves existing Bookings as they are, even where they now break a rule.

### Capacity, features and groups

- **R-054** A client can give `capacity`, `features` and `group` when creating a Resource, and can change any of them later. One that is not given at creation is 0, an empty list and `null`, in that order, and one that is not given in a change stays as it was. A value that is not as the domain model describes is refused with `invalid_setting`. Every Resource the service returns includes all three, with its features in the order they were given.
- **R-055** A User can give `party_size` when creating a Booking. If it is not given, it is 1. A number that is not a whole number from 1 to 1000 is refused with `invalid_party`. Every Booking the service returns includes its `party_size`.
- **R-056** When a Resource's capacity is above 0, a Booking on it can be for no more people than the capacity. Creating a Booking, or changing its `party_size`, so that it is for more is refused with `over_capacity`. Lowering the capacity leaves existing Bookings as they are.
- **R-057** A User can give `notes` when creating a Booking. If they are not given, they are empty. Notes longer than 1000 characters are refused with `invalid_notes`. Every Booking the service returns includes its `notes`.
- **R-058** R-012, R-013 and R-035 cover `party_size` and `notes` as they cover `title`. The User an active Booking belongs to can change either, alone or together with other fields, and a change that alters either is recorded in the history with its value before and after. Like a title, both can still be changed on a retired Resource. A Booking that is created as part of a Series or from a waiting entry has a party size of 1 and empty notes.
- **R-059** The answer of R-041 can be narrowed. With `min_capacity`, only Resources whose capacity is at least that number are given, which leaves out every Resource whose capacity is not stated. With `features`, one or more labels separated by commas, only Resources that have every one of them. With `group`, only Resources in that group.
- **R-060** The list of R-003 can be narrowed with `features` and `group` in the same way.
- **R-061** A User can ask for a Booking on any Resource of a group, by naming the group and giving what a new Booking takes. If no Resource in the group is left that is not retired, the request is refused with `not_found`. It must pass R-004 to R-006, R-055 and R-057, and is refused as they say. The service then goes through the Resources of the group that are not retired, in the order of R-003, and creates the Booking on the first one on which it would not be refused. If it would be refused on every one of them, the request is refused with `none_free`.
- **R-062** R-061 holds when requests arrive at the same time. If more requests for one interval are made together than the group has Resources that can take it, each of those Resources gets exactly one of the Bookings and every other request is refused with `none_free`.

### Closures

- **R-063** A client can add a Closure to a Resource by giving a `title`, a `start` and an `end`. The title follows the rule in R-004. `start` and `end` must be instants, otherwise the request is refused with `invalid_time`. They must be slot boundaries, with `end` later than `start` and no more than 31 days after it, otherwise `invalid_interval`. A Closure may lie in the past and may overlap other Closures. Adding one to a retired Resource is refused with `resource_retired`.
- **R-064** A Closure cannot be put over a Booking. If it would overlap an active Booking on its Resource, the request is refused with `conflict`.
- **R-065** A Booking cannot overlap a Closure of its Resource. Creating a Booking, or changing its `start` or `end`, so that it would is refused with `closed`.
- **R-066** A client can fetch one Closure by its id, and can list the Closures of a Resource that overlap a window given by `from` and `to`, ordered by `start`, under the rules R-010 gives for a window.
- **R-067** A client can remove a Closure, on any Resource. It is then gone: fetching it is refused with `not_found`, and its time no longer counts for R-065.
- **R-068** The time of a Closure counts as not free. Availability (R-014) leaves it out, still giving the fewest possible intervals. The next free slot (R-039) and the free Resources (R-041) pass over anything on which a new Booking would be refused with `closed`.
- **R-069** R-064 and R-065 hold when requests arrive at the same time. If a Closure and Bookings that overlap it are requested together, either the Closure is added and none of those Bookings is created, or the Closure is refused.

### The waiting list

Joining and leaving a waiting list are done for a User as R-015 describes.

- **R-070** A User can join the waiting list of a Resource by giving a `title`, a `start` and an `end`. The request is checked as a request to create a Booking with those values would be, and is refused the same way when a reason listed before `conflict` in section 4 applies. If `conflict` does not apply, because no Booking is in the way, it is refused with `not_needed`. Otherwise a waiting entry is created, with the status `waiting`. Reasons listed after `conflict` are not looked at.
- **R-071** Whenever a Booking on a Resource is cancelled, is changed so that its `start` or `end` is different, or is moved to another Resource, the service goes through that Resource's `waiting` entries in the order they were created. For each one, if the Booking the entry asks for would not be refused for any reason, the service creates it for the entry's User, the entry becomes `fulfilled`, and its `booking_id` becomes the id of the new Booking. An entry whose Booking would be refused stays as it is. A request that cancels several Bookings causes this once for each Resource, after all of them are cancelled. It is done before the request that caused it is answered.
- **R-072** A Booking created from a waiting entry is a Booking like any other, and its history begins with a `created` entry by the entry's User. It counts for every rule at once, so an entry later in the same pass can stay waiting because of it.
- **R-073** The User a waiting entry belongs to can withdraw it. Its status becomes `withdrawn`, and it is never fulfilled. Anyone else is refused with `forbidden`. Withdrawing an entry that is not `waiting` is refused with `not_waiting`.
- **R-074** A client can fetch one waiting entry by its id, whatever its status. A client can list the `waiting` entries of a Resource, and can list every waiting entry that belongs to a User, whatever its status. Both lists are in the order the entries were created.
- **R-075** R-071 holds when requests arrive at the same time. However many Bookings are cancelled together, no waiting entry is fulfilled more than once, and R-007 still holds.

### Moving and handing over

- **R-076** The User an active Booking belongs to can move it to another Resource by naming that Resource. The Booking keeps its interval and everything else about it. On the new Resource it must pass every rule a new Booking there would have to pass, counting the User's Bookings already there for R-025 and R-051, and the request is refused as creating that Booking would be. Naming a Resource that does not exist is refused with `unknown_resource`. A move from or to a retired Resource is refused with `resource_retired`.
- **R-077** A move adds one `moved` entry to the Booking's history, whose `changes` gives `resource_id` before and after. A Booking in a Series stays in it. Moving a Booking to the Resource it is already on succeeds and changes nothing.
- **R-078** The User an active Booking belongs to can hand it over to another User by giving that User's id. Leading and trailing whitespace is removed from the id, which must then be 1 to 100 characters long, otherwise the request is refused with `invalid_user`. From then on the Booking belongs to the other User in every way. R-025 and R-051 apply to the User receiving it as if that User were creating it, and where they would refuse that, the request is refused with `limit_reached`. A Booking on a retired Resource can still be handed over.
- **R-079** A hand-over adds one `transferred` entry to the Booking's history, whose `changes` gives `user_id` before and after. Handing a Booking to the User it already belongs to succeeds and changes nothing. A Booking in a Series stays in it, the Series still belongs to the User who created it, and cancelling the Series (R-033) still cancels the Booking.
- **R-080** R-007 holds for moves made at the same time as anything else. If several Bookings whose intervals overlap are moved together to one Resource, exactly one of the moves succeeds.

### Versions

- **R-081** Every Booking the service returns includes its `version`.
- **R-082** A request that changes, cancels, moves or hands over a Booking may carry an `If-Match` header holding a version. If that is not the Booking's version at that moment, the request is refused with `stale`.
- **R-083** R-082 holds when requests arrive at the same time. If several requests that would each add an entry to a Booking's history are made together, each carrying the Booking's version, exactly one of them succeeds. Each of the others is refused, with `stale` unless a reason listed before it in section 4 applies.

### A Series as a whole

- **R-084** The User a Series belongs to can give it a new title, under the rule in R-004. Every active Booking of the Series whose `start` is later than now gets that title, as if each had been changed on its own, and its other Bookings stay as they are. Anyone else is refused with `forbidden`. A Series has a `title`, which is the one it was created with until it is given a new one, and every Series the service returns includes it.
- **R-085** The User a Series belongs to can extend it by giving a `count` of further Bookings. A `count` that is not a whole number of at least 1, or that would give the Series more than 30 Bookings, is refused with `invalid_repeat`. Each new Booking comes one day, or seven days, after the place R-029 gave the one before it, whatever has been changed since. The new Bookings have the title the Series was last given, are on the Resource the Series was created on, and belong to the User the Series belongs to. The Series' `count` grows by the number added. Anyone else is refused with `forbidden`.
- **R-086** An extension is made whole or not at all, as R-030 and R-031 say for creating a Series. On a retired Resource it is refused with `resource_retired`.
- **R-087** R-030 covers every rule in this Spec that can refuse a new Booking. Each Booking of a Series, when the Series is created or extended, must also pass R-048 to R-051 and R-065. For R-051 the Bookings one request creates are taken first to last, and each counts for the ones after it, so a Series that would take its User past the weekly limit is refused with `limit_reached`.

### Still more ways to read

- **R-088** The list of R-010 can be narrowed to the Bookings of one User by giving `user_id`, and the list of R-040 to the Bookings on one Resource by giving `resource_id`. A value that matches nothing gives an empty list.
- **R-089** Every Resource has a history, which a client can fetch. It begins with one `created` entry. A change that alters at least one setting adds one `changed` entry, whose `changes` names each altered setting with its value before and after. A change that alters nothing adds no entry. Retiring adds one `retired` entry. In each entry `by` is the User the request was made for, or `null` when it named none. A refused request adds nothing.
- **R-090** A client can ask for a summary of a Resource day by day, from a date `from` to a date `to`, both included. Each must be a date, otherwise the request is refused with `invalid_date`. `to` must be no earlier than `from` and no more than 30 days after it, otherwise `invalid_interval`. For each day, in order, the answer gives its `date`, its `open_minutes` (the minutes of that day inside the Resource's opening hours), its `booked_minutes` and `bookings` (as R-042 defines them, with that day as the window) and its `free_minutes` (the total length of what R-014 gives, with that day as the window).
- **R-091** A client can ask how much a User has booked within a window given by `from` and `to`, under the rules R-042 gives for a window. The answer gives `booked_minutes` and `bookings` as R-042 defines them, counted over the User's active Bookings on every Resource. Under `by_resource` it gives the same two numbers for each Resource that has at least one of those Bookings, keyed by Resource id.
- **R-092** A client can fetch the list of R-010 as CSV, with the same window, the same order and the same choice about cancelled Bookings. The answer has the content type `text/csv`. Its first line is `id,user_id,title,start,end,status,party_size`, and each line after it is one Booking with those values. Values are quoted as RFC 4180 describes, so a title may hold commas, quotation marks and line breaks.

### Cancelling many at once

- **R-093** A User can cancel all of their own Bookings in a window at once, by giving `from` and `to` under the rules of R-010. Every active Booking that belongs to the User, on any Resource, whose `start` is at or after `from`, earlier than `to` and later than now becomes cancelled, as if each had been cancelled on its own. The answer lists those Bookings, ordered by `start`. The request succeeds even when it cancels nothing. A User who asks this for another User's Bookings is refused with `forbidden`.

### Everything in this Spec is kept

- **R-094** R-017 and R-043 cover everything in this Spec. After the service stops and starts again, every setting, Closure, waiting entry, version and Resource history is as it was.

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
| 2 | `not_found` | 404 | The Resource, Booking, Series, Closure or waiting entry in the path does not exist, or see R-061 |
| 3 | `invalid_request` | 400 | See below |
| 4 | `forbidden` | 403 | The Booking, Series or waiting entry belongs to another User, or see R-093 |
| 5 | `stale` | 409 | See R-082 |
| 6 | `already_cancelled`, `not_waiting` | 409 | The Booking is cancelled, or see R-073 |
| 7 | `unknown_resource` | 422 | See R-076 |
| 8 | `resource_retired` | 409 | See R-028, R-063 and R-076 |
| 9 | `invalid_name`, `invalid_title` | 422 | See R-001 and R-004 |
| 10 | `invalid_hours` | 422 | See R-021 |
| 11 | `invalid_limit` | 422 | See R-024 |
| 12 | `invalid_setting` | 422 | See R-047 and R-054 |
| 13 | `invalid_repeat` | 422 | See R-029 and R-085 |
| 14 | `invalid_party` | 422 | See R-055 |
| 15 | `invalid_notes` | 422 | See R-057 |
| 16 | `invalid_user` | 422 | See R-078 |
| 17 | `invalid_time` | 422 | A value that must be an instant is not one |
| 18 | `invalid_date` | 422 | See R-090 |
| 19 | `invalid_interval` | 422 | See R-005, R-010, R-014, R-039, R-042, R-063 and R-090 |
| 20 | `in_the_past` | 422 | See R-006 |
| 21 | `too_soon` | 422 | See R-049 |
| 22 | `too_far_ahead` | 422 | See R-050 |
| 23 | `too_short`, `too_long` | 422 | See R-048 |
| 24 | `outside_hours` | 422 | See R-022 |
| 25 | `closed` | 422 | See R-065 |
| 26 | `over_capacity` | 422 | See R-056 |
| 27 | `name_taken`, `conflict` | 409 | See R-002, R-007 and R-064 |
| 28 | `not_needed`, `none_free` | 409 | See R-070 and R-061 |
| 29 | `limit_reached` | 409 | See R-025, R-051 and R-078 |

A request is refused with `invalid_request` when:

- the body is not a JSON object, or a required field or query parameter is missing;
- a field has the wrong JSON type. `opens`, `closes` and `group` are each a string or `null`. `daily_limit`, `count`, the five Booking rules, `capacity` and `party_size` are numbers. `features` is a list of strings. `notes`, `resource_id` and `user_id` are strings;
- a Booking change names none of `title`, `start`, `end`, `party_size` and `notes`, or a Resource change names none of its settings, which are `opens`, `closes`, `daily_limit`, the five Booking rules, `capacity`, `features` and `group`;
- `include_cancelled` or `include_retired` is neither `true` nor `false`, `minutes` is not a whole number written in digits, or `min_capacity` is not a whole number from 1 to 1000 written in digits;
- `features` in a query is not one or more labels separated by commas, or `group` in a query is not a label;
- the idempotency key is longer than 100 characters, or `If-Match` is not a whole number written in digits.

The `Idempotency-Key` and `If-Match` headers count only on the requests the interface shows them on, and are ignored on every other.

## 5. Constraints

- The service is written in Python 3.12. It may use any library that can be installed from PyPI when the image is built.
- All data is kept in SQLite. The service uses no other database or outside service, and needs no network access while running.
- The repository has a `Dockerfile` at its root. `docker build .` with no build arguments produces an image that, started with no arguments and no environment variables, serves HTTP on port 8080.
- `GET /healthz` answers 200 as soon as the service can handle requests, which must be within 30 seconds of starting.
- Everything the service needs to keep is stored under `/data`. When `/data` is empty the service starts with no Resources and no Bookings.
- The repository contains automated tests for the Requirements and a `README.md` that gives the one command that runs them.

## 6. Out of scope

Do not build any of these: user accounts, sign-in or roles; time zones other than UTC; renaming or deleting Resources; changing the times of a Series as a whole; changing a Closure or a waiting entry once it exists; notifications; a user interface; paging of lists; rate limiting.
