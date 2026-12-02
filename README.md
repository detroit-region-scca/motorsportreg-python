# motorsportreg-python

A small Python client for the [MotorsportReg](https://www.motorsportreg.com/) REST API. It uses only the
standard library and runs on Python 3.10 and later.

This project is not made or endorsed by MotorsportReg. Use of their API is
[subject to their approval and terms](https://api.motorsportreg.com/), including showing a "Powered by
MotorsportReg" logo next to data you display.

## Install

```
pip install motorsportreg
```

## A club's calendar (no sign-in)

```python
from motorsportreg import Client, find_by_tag

msr = Client()
events = msr.organization_calendar("85F4C75E-1D72-822B-79AE5F3DAFA10C44", archive=True, start="2026-01-01")

for e in events:
    print(e.start, e.name, "CANCELLED" if e.looks_cancelled else "", e.url)

# Clubs often put their own code in the event name, like "Solo #6: Fall into Autumn #DRR7O".
solo6 = find_by_tag(events, "#DRR7O")
```

By default MotorsportReg returns only events from today on. Pass `archive=True` for past events, and `start`
and `end` to limit the range. Other filters: `exclude_cancelled`, `types`, `postalcode`, `radius`, `country`, and
`include_hidden` (needs an admin sign-in for that club).

Each `Event` has `id`, `name`, `start`, `end`, `cancelled`, `public`, `type`, `url`, `organization_id`,
`organization_name`, `venue`, `registration_opens`, `registration_closes`, `description_html`, `image_url` and
`raw` (the original JSON). Two helpers:

- `looks_cancelled` is true when MotorsportReg flags the event cancelled **or** its name says so. Organizers
  often only rename it.
- `has_tag("#CODE")` looks for the code as a whole word in the name or in the event page link. The API cuts names
  at 50 characters, and the link often keeps a code that the name lost.

Your organization id is the 35-character id in the calendar links of your club's MotorsportReg pages, or in
`me()` once signed in.

## Signed-in resources

An organization admin's own username and password, for in-house scripts:

```python
from motorsportreg import BasicAuth, Client

msr = Client(organization_id="YOUR-ORG-ID", auth=BasicAuth("admin@example.org", "password"))
msr.attendees(event_id)
msr.assignments(event_id)              # or attendee_id= / segment_id=
msr.members()
```

OAuth 1.0a, for apps that act for other users (register your app with MotorsportReg first):

```python
from motorsportreg import Client, OAuth1

msr = Client(auth=OAuth1(CONSUMER_KEY, CONSUMER_SECRET))
token, secret, url = msr.request_token(callback="https://your.app/msr/callback")
# send the user to url; MotorsportReg sends them back with oauth_verifier
access_token, access_secret = msr.access_token(token, secret, verifier)

msr = Client(auth=OAuth1(CONSUMER_KEY, CONSUMER_SECRET, access_token, access_secret))
msr.me()
```

## Every resource

| Method | Resource | Sign-in |
|---|---|---|
| `organization_calendar(org_id, ...)` | `GET /calendars/organization/{id}` | none |
| `organization_type_calendar(type_id, org_id)` | `GET /calendars/organization/{id}/type/{type}` | none |
| `entry_list(event_id)` | `GET /events/{id}/entrylist` | none (organizer decides what shows) |
| `calendar(...)`, `event(id)`, `venue_calendar(id)`, `type_calendar(id)`, `postal_code(code)` | `/calendars...`, `/postalcodes/{code}` | yes |
| `attendees`, `assignments`, `assignment`, `segments`, `timing_feed` | `/events/{id}/...` | org admin |
| `delete_attendee`, `undo_checkin` | `DELETE /events/{id}/attendees/...` | org admin |
| `members`, `member`, `member_types`, `member_vehicles`, `delete_member` | `/members...` | org admin |
| `add_credit`, `delete_credit`, `logbook`, `logbook_types`, `add_logbook_entry`, `delete_logbook_entry` | `/members/{id}/credits`, `/logbooks` | org admin |
| `profile(id)` | `GET /profiles/{id}` | yes |
| `me`, `my_vehicles`, `my_events` | `/me...` | OAuth |
| `request_token`, `access_token` | `/tokens/...` | OAuth consumer key |
| `request(method, path, params, json_body=, form=)` | anything else | |

Calendar methods return `Event` objects. The others return MotorsportReg's JSON as plain dicts and lists,
because MotorsportReg does not publish schemas for them. List methods follow extra pages when the server reports
them.

Errors: `AuthError` (401/403), `NotFound` (404) and `MotorsportRegError` for everything else, each with `.status`
and `.body`.

## Develop

```
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest            # offline, with made-up events
MSR_LIVE=1 .venv/bin/pytest # also reads one real public calendar
```

Contributions welcome. Tests never contain real people's data.

## Release

Set `__version__` in `src/motorsportreg/__init__.py`, then publish a GitHub release tagged `v` plus that version
(for example `v0.1.1`). The `publish` workflow tests, builds and uploads it to PyPI.
