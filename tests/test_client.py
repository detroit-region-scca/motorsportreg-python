"""Tests run against a fake HTTP layer with made-up events: no network, no real people."""
import json
from datetime import date

import pytest

from motorsportreg import AuthError, BasicAuth, Client, MotorsportRegError, NotFound, OAuth1, find_by_tag
from motorsportreg.auth import sign_hmac_sha1, signature_base_string

ORG = 'AAAAAAAA-BBBB-CCCC-DDDDEEEEFFFF0000'


def ev(i, name, start, end=None, cancelled=False, slug=None):
    return {
        'id': f'EV{i}', 'uri': f'/calendars/EV{i}', 'name': name, 'cancelled': cancelled, 'public': True,
        'start': start, 'end': end or start, 'type': 'Autocross/Solo',
        'detailuri': f'https://www.MotorsportReg.com/events/{slug or f"event-{i}"}?utm_source=apis&utm_content=json',
        'organization': {'uri': f'/calendars/organization/{ORG}', 'name': 'Example Club'},
        'venue': {'uri': '/calendars/venue/V1', 'name': 'Test Lot', 'city': 'Springfield', 'region': 'MI',
                  'postalCode': '48000', 'geo': {'type': 'Point', 'coordinates': [-83.1, 42.5]}},
        'registration': {'start': '2026-03-01 05:00', 'end': '2026-04-10 03:59'},
        'image': {'standard': '//dl.example/x.png'}, 'description': '<p>Hi</p>',
    }


EVENTS = [
    ev(1, 'Club Solo #6: Fall into Autumn #ABC12', '2026-09-27', slug='club-solo-6-fall-into-autumn-abc12-lot-111'),
    ev(2, 'Press on Regardless (#ABC34)', '2026-09-11', '2026-09-12'),
    ev(3, 'Spring Rally-CANCELLED', '2026-04-18'),
    ev(4, 'Summer Race-COMPETITORS #A', '2026-05-23', slug='summer-race-competitors-abc56-track-222'),
    ev(5, 'Hill Climb - Volunteers #ABC78', '2026-06-01', cancelled=True),
]


class Fake:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body))
        status, payload = self.answers.pop(0)
        return status, payload if isinstance(payload, bytes) else json.dumps(payload).encode()


def page(events, page_no=1, remaining=0):
    return {'response': {'recordset': {'total': len(events), 'remaining': remaining, 'page': page_no}, 'events': events}}


def test_organization_calendar_parses_events_and_params():
    fake = Fake((200, page(EVENTS)))
    got = Client(send=fake).organization_calendar(ORG, archive=True, start=date(2026, 1, 1), types=['a', 'b'])
    method, url, headers, _ = fake.calls[0]
    assert method == 'GET' and url.startswith(f'https://api.motorsportreg.com/rest/calendars/organization/{ORG}.json?')
    assert 'archive=true' in url and 'start=2026-01-01' in url and 'types=a%2Cb' in url and 'end=' not in url
    assert 'X-Organization-Id' not in headers and 'Authorization' not in headers
    e = got[0]
    assert (e.id, e.start, e.end, e.type) == ('EV1', date(2026, 9, 27), date(2026, 9, 27), 'Autocross/Solo')
    assert e.url == 'https://www.motorsportreg.com/events/club-solo-6-fall-into-autumn-abc12-lot-111'
    assert e.organization_id == ORG and e.venue.city == 'Springfield' and e.venue.latitude == 42.5
    assert e.registration_opens.isoformat() == '2026-03-01T05:00:00' and e.image_url == 'https://dl.example/x.png'
    assert got[1].end == date(2026, 9, 12)


def test_cancelled_flag_and_name():
    got = [e for e in (Client(send=Fake((200, page(EVENTS)))).organization_calendar(ORG))]
    assert [e.looks_cancelled for e in got] == [False, False, True, False, True]
    assert [e.cancelled for e in got] == [False, False, False, False, True]


def test_tags_match_whole_words_in_name_or_link():
    got = Client(send=Fake((200, page(EVENTS)))).organization_calendar(ORG)
    assert [e.id for e in find_by_tag(got, '#ABC12')] == ['EV1']
    assert [e.id for e in find_by_tag(got, 'abc34')] == ['EV2']         # '#' optional, any case, inside "(...)"
    assert [e.id for e in find_by_tag(got, '#ABC56')] == ['EV4']        # name cut short; the link keeps it
    assert find_by_tag(got, '#ABC1') == [] and find_by_tag(got, '') == [] and find_by_tag(got, '#A') == [got[3]]


def test_pages_are_followed():
    fake = Fake((200, page(EVENTS[:2], 1, 3)), (200, page(EVENTS[2:], 2, 0)))
    got = Client(send=fake).organization_calendar(ORG)
    assert len(got) == 5 and 'page=2' in fake.calls[1][1]


def test_errors():
    with pytest.raises(AuthError) as e:
        Client(send=Fake((401, b'nope'))).members()
    assert e.value.status == 401 and e.value.body == 'nope'
    with pytest.raises(NotFound):
        Client(send=Fake((404, b''))).member('x')
    with pytest.raises(MotorsportRegError):
        Client(send=Fake((500, b'boom'))).me()
    with pytest.raises(MotorsportRegError):
        Client(send=Fake((200, b'<html>'))).me()

    def down(*a):
        raise OSError('no route')
    with pytest.raises(MotorsportRegError):
        Client(send=down).me()
    with pytest.raises(ValueError):
        Client().organization_calendar()


def test_basic_auth_and_org_header():
    fake = Fake((200, {'response': {'attendees': [{'id': 'A1'}]}}))
    got = Client(ORG, BasicAuth('admin', 's3cret'), send=fake).attendees('EV1')
    _, url, headers, _ = fake.calls[0]
    assert got == [{'id': 'A1'}] and url.endswith('/events/EV1/attendees.json')
    assert headers['X-Organization-Id'] == ORG and headers['Authorization'] == 'Basic YWRtaW46czNjcmV0'
    assert 's3cret' not in repr(BasicAuth('admin', 's3cret'))


def test_nested_lists_and_writes():
    fake = Fake((200, {'response': {'members': {'member': [{'id': 'M1'}]}}}), (200, b''))
    c = Client(ORG, BasicAuth('a', 'b'), send=fake)
    assert c.members() == [{'id': 'M1'}]
    assert c.add_credit('M1', amount=25, note='Worker credit') == {}
    method, url, headers, body = fake.calls[1]
    assert method == 'POST' and url.endswith('/members/M1/credits.json')
    assert headers['Content-Type'] == 'application/x-www-form-urlencoded' and body == b'amount=25&note=Worker+credit'


def test_oauth_signature_matches_the_spec_example():
    # OAuth 1.0 spec, appendix A.5.1-A.5.2 (photos.example.net).
    params = [('file', 'vacation.jpg'), ('size', 'original'), ('oauth_consumer_key', 'dpf43f3p2l4k3l03'),
              ('oauth_token', 'nnch734d00sl2jdk'), ('oauth_signature_method', 'HMAC-SHA1'),
              ('oauth_timestamp', '1191242096'), ('oauth_nonce', 'kllo9940pd9333jh'), ('oauth_version', '1.0')]
    base = signature_base_string('GET', 'http://photos.example.net/photos', params)
    assert base == ('GET&http%3A%2F%2Fphotos.example.net%2Fphotos&file%3Dvacation.jpg%26oauth_consumer_key%3D'
                    'dpf43f3p2l4k3l03%26oauth_nonce%3Dkllo9940pd9333jh%26oauth_signature_method%3DHMAC-SHA1%26'
                    'oauth_timestamp%3D1191242096%26oauth_token%3Dnnch734d00sl2jdk%26oauth_version%3D1.0%26size%3Doriginal')
    assert sign_hmac_sha1(base, 'kd94hf93k423kf44', 'pfkkdhi9sl3r4s00') == 'tR3+Ty81lMeYAr/Fid0kMTYa/WM='
    signer = OAuth1('dpf43f3p2l4k3l03', 'kd94hf93k423kf44', 'nnch734d00sl2jdk', 'pfkkdhi9sl3r4s00',
                    nonce='kllo9940pd9333jh', timestamp=1191242096)
    h = signer.headers('GET', 'http://photos.example.net/photos?file=vacation.jpg&size=original', {})['Authorization']
    assert 'oauth_signature="tR3%2BTy81lMeYAr%2FFid0kMTYa%2FWM%3D"' in h


def test_oauth_handshake():
    fake = Fake((200, b'oauth_token=rt&oauth_token_secret=rs&oauth_callback_confirmed=true'),
                (200, b'oauth_token=at&oauth_token_secret=as'))
    c = Client(auth=OAuth1('ck', 'cs'), send=fake)
    token, secret, url = c.request_token()
    assert (token, secret) == ('rt', 'rs') and url.endswith('/index.cfm/event/oauth?oauth_token=rt')
    assert 'oauth_callback="oob"' in fake.calls[0][2]['Authorization']
    assert c.access_token(token, secret, 'v123') == ('at', 'as')
    h = fake.calls[1][2]['Authorization']
    assert 'oauth_token="rt"' in h and 'oauth_verifier="v123"' in h
    assert isinstance(c.auth, OAuth1) and c.auth.token == ''          # the client's own signer is unchanged


def test_event_by_id_and_unknown_filters():
    c = Client(auth=BasicAuth('a', 'b'), send=Fake((200, {'response': {'event': EVENTS[1]}})))
    assert c.event('EV2').name == 'Press on Regardless (#ABC34)'
    with pytest.raises(TypeError):
        Client().calendar(starts='2026-01-01')
