"""The MotorsportReg REST API client. Standard library only.

    from motorsportreg import Client
    msr = Client()
    for e in msr.organization_calendar('85F4C75E-1D72-822B-79AE5F3DAFA10C44', archive=True):
        print(e.start, e.name, e.url)

Calendar methods return Event objects. Every other method returns the API's own JSON (the dict inside its
"response" wrapper), because MotorsportReg does not publish schemas for them. Client.request() reaches any resource.
API reference: https://api.motorsportreg.com/
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

from . import __version__
from .auth import OAuth1, authorize_url
from .errors import AuthError, MotorsportRegError, NotFound
from .models import Event

BASE_URL = 'https://api.motorsportreg.com/rest'


def _param(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (date, datetime)):
        return v.isoformat()[:10]
    if isinstance(v, (list, tuple, set)):
        return ','.join(str(x) for x in v)
    return str(v)


def _urllib_send(method, url, headers, body, timeout):
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Client:
    """organization_id: sent as X-Organization-Id, which organization-level resources need (35 characters, found
    in your organization's MotorsportReg admin pages or with me()). auth: None for public resources, BasicAuth or
    OAuth1 for the rest. send: replace the HTTP layer, e.g. in tests: send(method, url, headers, body, timeout)
    -> (status, bytes)."""

    def __init__(self, organization_id=None, auth=None, *, timeout=15, base_url=BASE_URL, user_agent=None, send=None):
        self.organization_id = organization_id
        self.auth = auth
        self.timeout = timeout
        self.base_url = base_url.rstrip('/')
        self.user_agent = user_agent or f'motorsportreg-python/{__version__}'
        self._send = send or _urllib_send

    # ---------- the one place requests are made ----------

    def request(self, method, path, params=None, *, json_body=None, form=None, organization_id=None, raw=False):
        """Call any resource. path is like '/events/{id}/attendees' (the '.json' suffix is added). Returns the
        dict inside the "response" wrapper, or the decoded body when there is no wrapper; with raw=True, the bytes."""
        method = method.upper()
        params = {k: _param(v) for k, v in (params or {}).items() if v is not None}
        url = f'{self.base_url}/{path.strip("/")}'
        if not raw and not url.endswith(('.json', '.xml', '.jsonp')):
            url += '.json'
        if params:
            url += '?' + urllib.parse.urlencode(params)
        headers = {'Accept': 'application/json', 'User-Agent': self.user_agent}
        org = organization_id or self.organization_id
        if org:
            headers['X-Organization-Id'] = org
        body = None
        signed_params = {}
        if json_body is not None:
            body = json.dumps(json_body).encode()
            headers['Content-Type'] = 'application/json'
        elif form is not None:
            form = {k: _param(v) for k, v in form.items() if v is not None}
            body = urllib.parse.urlencode(form).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            signed_params = form            # RFC 5849: form fields are part of the signature
        if self.auth is not None:
            headers.update(self.auth.headers(method, url, signed_params))
        try:
            status, data = self._send(method, url, headers, body, self.timeout)
        except OSError as e:
            raise MotorsportRegError(f'{method} {path}: could not reach MotorsportReg ({e})') from e
        if status in (401, 403):
            raise AuthError(f'{method} {path}: {status}, sign in with an account allowed to see this', status, _snip(data))
        if status == 404:
            raise NotFound(f'{method} {path}: not found', status, _snip(data))
        if status >= 400:
            raise MotorsportRegError(f'{method} {path}: HTTP {status}', status, _snip(data))
        if raw:
            return data
        if not data or not data.strip():
            return {}
        try:
            decoded = json.loads(data)
        except ValueError as e:
            raise MotorsportRegError(f'{method} {path}: the answer was not JSON', status, _snip(data)) from e
        return decoded.get('response', decoded) if isinstance(decoded, dict) else decoded

    def _list(self, path, params=None, **kw):
        """Every item of a list resource, following 'remaining' pages when the server reports more."""
        params = dict(params or {})
        out, seen_pages = [], 0
        while True:
            resp = self.request('GET', path, params, **kw)
            items = _items(resp)
            out += items
            rs = resp.get('recordset') if isinstance(resp, dict) else None
            seen_pages += 1
            try:
                remaining, page = int(rs.get('remaining', 0)), int(rs.get('page', seen_pages))
            except (AttributeError, TypeError, ValueError):
                return out
            if remaining <= 0 or not items or seen_pages >= 100:
                return out
            params['page'] = page + 1

    # ---------- calendars (Event objects) ----------

    def organization_calendar(self, organization_id=None, *, start=None, end=None, archive=False,
                              exclude_cancelled=False, types=None, include_hidden=False, postalcode=None,
                              radius=None, country=None):
        """An organization's events. No sign-in needed, except include_hidden (an admin of that organization).

        By default MotorsportReg returns only events from today on: pass archive=True for past ones, and start/end
        (dates) for events that overlap that range."""
        org = organization_id or self.organization_id
        if not org:
            raise ValueError('organization_id is required')
        params = dict(start=start, end=end, archive=archive or None, exclude_cancelled=exclude_cancelled or None,
                      types=types, include_hidden=include_hidden or None, postalcode=postalcode, radius=radius,
                      country=country)
        return [Event.from_api(e) for e in self._list(f'/calendars/organization/{org}', params,
                                                      organization_id=org if include_hidden else None)]

    def organization_type_calendar(self, type_id, organization_id=None, **filters):
        org = organization_id or self.organization_id
        if not org:
            raise ValueError('organization_id is required')
        return [Event.from_api(e) for e in self._list(f'/calendars/organization/{org}/type/{type_id}', _filters(filters))]

    def calendar(self, **filters):
        """Every event on MotorsportReg from today on (signed in). Filters as organization_calendar."""
        return [Event.from_api(e) for e in self._list('/calendars', _filters(filters))]

    def event(self, event_id):
        """One calendar event by its id (signed in)."""
        resp = self.request('GET', f'/calendars/{event_id}')
        found = resp.get('event') if isinstance(resp, dict) else None
        if found is None:
            items = _items(resp)
            found = items[0] if items else resp
        return Event.from_api(found)

    def venue_calendar(self, venue_id, **filters):
        return [Event.from_api(e) for e in self._list(f'/calendars/venue/{venue_id}', _filters(filters))]

    def type_calendar(self, type_id, **filters):
        return [Event.from_api(e) for e in self._list(f'/calendars/type/{type_id}', _filters(filters))]

    def postal_code(self, postal_code):
        return self.request('GET', f'/postalcodes/{postal_code}')

    # ---------- an event's people (organization admin) ----------

    def entry_list(self, event_id):
        """The public entry list, as the organizer chose to show it (no sign-in)."""
        return self._list(f'/events/{event_id}/entrylist')

    def attendees(self, event_id):
        return self._list(f'/events/{event_id}/attendees')

    def assignments(self, event_id, *, attendee_id=None, segment_id=None):
        if attendee_id and segment_id:
            raise ValueError('pass attendee_id or segment_id, not both')
        if attendee_id:
            return self._list(f'/events/{event_id}/attendees/{attendee_id}/assignments')
        if segment_id:
            return self._list(f'/events/{event_id}/segments/{segment_id}/assignments')
        return self._list(f'/events/{event_id}/assignments')

    def assignment(self, event_id, assignment_id):
        return self.request('GET', f'/events/{event_id}/assignments/{assignment_id}')

    def segments(self, event_id):
        return self._list(f'/events/{event_id}/segments')

    def timing_feed(self, event_id, segment_id=None):
        path = f'/events/{event_id}/segments/{segment_id}/feeds/timing' if segment_id else f'/events/{event_id}/feeds/timing'
        return self.request('GET', path)

    def delete_attendee(self, event_id, attendee_id):
        return self.request('DELETE', f'/events/{event_id}/attendees/{attendee_id}')

    def undo_checkin(self, event_id, attendee_id):
        return self.request('DELETE', f'/events/{event_id}/attendees/{attendee_id}/checkin')

    # ---------- members (organization admin) ----------

    def members(self):
        return self._list('/members')

    def member(self, member_id):
        return self.request('GET', f'/members/{member_id}')

    def member_types(self):
        return self._list('/members/types')

    def member_vehicles(self, member_id, vehicle_id=None):
        if vehicle_id:
            return self.request('GET', f'/members/{member_id}/vehicles/{vehicle_id}')
        return self._list(f'/members/{member_id}/vehicles')

    def delete_member(self, member_id):
        return self.request('DELETE', f'/members/{member_id}')

    def add_credit(self, member_id, **fields):
        """Fields as MotorsportReg documents them for credits (sent as a form)."""
        return self.request('POST', f'/members/{member_id}/credits', form=fields)

    def delete_credit(self, member_id, credit_id):
        return self.request('DELETE', f'/members/{member_id}/credits/{credit_id}')

    def logbook(self, member_id):
        return self._list(f'/members/{member_id}/logbook')

    def logbook_types(self):
        return self._list('/logbooks/types')

    def add_logbook_entry(self, **fields):
        return self.request('POST', '/logbooks', form=fields)

    def delete_logbook_entry(self, entry_id):
        return self.request('DELETE', f'/logbooks/{entry_id}')

    def profile(self, profile_id):
        return self.request('GET', f'/profiles/{profile_id}')

    # ---------- the signed-in user (OAuth) ----------

    def me(self):
        """The signed-in user's profile and organizations (their ids are what X-Organization-Id wants)."""
        return self.request('GET', '/me')

    def my_vehicles(self, vehicle_id=None):
        if vehicle_id:
            return self.request('GET', f'/me/vehicles/{vehicle_id}')
        return self._list('/me/vehicles')

    def my_events(self):
        return self._list('/me/events')

    # ---------- OAuth 1.0a handshake ----------

    def request_token(self, callback='oob'):
        """Step 1 (self.auth must be OAuth1 with your consumer key/secret): returns (token, secret, authorize_url)."""
        if not isinstance(self.auth, OAuth1):
            raise ValueError('request_token needs auth=OAuth1(consumer_key, consumer_secret)')
        signer = OAuth1(self.auth.consumer_key, self.auth.consumer_secret, callback=callback)
        got = self._token_call('/tokens/request', signer)
        return got['oauth_token'], got['oauth_token_secret'], authorize_url(got['oauth_token'])

    def access_token(self, request_token, request_secret, verifier):
        """Step 3: trade the approved request token for a permanent access token. Returns (token, secret)."""
        if not isinstance(self.auth, OAuth1):
            raise ValueError('access_token needs auth=OAuth1(consumer_key, consumer_secret)')
        signer = OAuth1(self.auth.consumer_key, self.auth.consumer_secret, request_token, request_secret, verifier=verifier)
        got = self._token_call('/tokens/access', signer)
        return got['oauth_token'], got['oauth_token_secret']

    def _token_call(self, path, signer):
        saved = self.auth
        self.auth = signer
        try:
            data = self.request('POST', path, raw=True)
        finally:
            self.auth = saved
        got = dict(urllib.parse.parse_qsl(data.decode()))
        if 'oauth_token' not in got:
            raise MotorsportRegError(f'POST {path}: no token in the answer', 200, _snip(data))
        return got


def _items(resp):
    """The list inside a list resource's response, e.g. response['events']."""
    if isinstance(resp, list):
        return resp
    if not isinstance(resp, dict):
        return []
    for key, value in resp.items():
        if key != 'recordset' and isinstance(value, list):
            return value
    for key, value in resp.items():        # XML-style nesting: {"attendees": {"attendee": [...]}}
        if key != 'recordset' and isinstance(value, dict):
            inner = [v for v in value.values() if isinstance(v, list)]
            if inner:
                return inner[0]
    return []


def _filters(f):
    unknown = set(f) - {'start', 'end', 'archive', 'exclude_cancelled', 'types', 'include_hidden', 'postalcode',
                        'radius', 'country'}
    if unknown:
        raise TypeError(f'unknown filter(s): {", ".join(sorted(unknown))}')
    return {k: (v or None) if isinstance(v, bool) else v for k, v in f.items()}


def _snip(data):
    return (data or b'')[:500].decode('utf-8', 'replace')
