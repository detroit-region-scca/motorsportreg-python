"""Typed views of calendar events. Every object keeps the server's original dict in .raw."""
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

_CANCEL = re.compile(r'cancell?ed', re.I)


def _date(value):
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _datetime(value):
    """Registration times come as 'YYYY-MM-DD HH:MM' with no zone (they appear to be UTC)."""
    if not value:
        return None
    for fmt in ('%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            pass
    return None


def clean_event_url(url):
    """An event page link without tracking parameters, on https://www.motorsportreg.com, or '' if it is not one."""
    if not url:
        return ''
    parts = urllib.parse.urlsplit(str(url).strip())
    if (parts.hostname or '').lower() not in ('motorsportreg.com', 'www.motorsportreg.com'):
        return ''
    path = parts.path.rstrip('/')
    if not re.fullmatch(r'/events/[A-Za-z0-9-]+', path):
        return ''
    return 'https://www.motorsportreg.com' + path


def _id_from_uri(uri):
    return str(uri or '').rstrip('/').rsplit('/', 1)[-1]


@dataclass
class Venue:
    id: str
    name: str
    city: str = ''
    region: str = ''
    postal_code: str = ''
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    raw: dict = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(cls, d):
        d = d or {}
        coords = ((d.get('geo') or {}).get('coordinates') or [None, None]) + [None, None]
        return cls(id=_id_from_uri(d.get('uri')), name=d.get('name', ''), city=d.get('city', ''),
                   region=d.get('region', ''), postal_code=d.get('postalCode', ''),
                   longitude=coords[0], latitude=coords[1], raw=d)


@dataclass
class Event:
    id: str
    name: str
    start: Optional[date]
    end: Optional[date]
    cancelled: bool
    public: bool
    type: str
    url: str
    organization_id: str
    organization_name: str
    venue: Optional[Venue]
    registration_opens: Optional[datetime]
    registration_closes: Optional[datetime]
    description_html: str = field(default='', repr=False)
    image_url: str = field(default='', repr=False)
    raw: dict = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(cls, d):
        org = d.get('organization') or {}
        reg = d.get('registration') or {}
        image = (d.get('image') or {}).get('standard') or ''
        return cls(
            id=d.get('id') or _id_from_uri(d.get('uri')),
            name=d.get('name', ''),
            start=_date(d.get('start')),
            end=_date(d.get('end')) or _date(d.get('start')),
            cancelled=bool(d.get('cancelled')),
            public=bool(d.get('public', True)),
            type=d.get('type', ''),
            url=clean_event_url(d.get('detailuri')),
            organization_id=_id_from_uri(org.get('uri')),
            organization_name=org.get('name', ''),
            venue=Venue.from_api(d['venue']) if d.get('venue') else None,
            registration_opens=_datetime(reg.get('start')),
            registration_closes=_datetime(reg.get('end')),
            description_html=d.get('description', ''),
            image_url=('https:' + image) if image.startswith('//') else image,
            raw=d,
        )

    @property
    def slug(self):
        """The last part of the event page link, e.g. 'solo-6-fall-into-autumn-drr7o-schoolcraft-pstc-scca-detroit-360990'."""
        return self.url.rsplit('/', 1)[-1] if self.url else ''

    @property
    def looks_cancelled(self):
        """True when MotorsportReg flags it cancelled, or the organizer only wrote 'Cancelled' in its name.

        Organizers often do the second without the first."""
        return self.cancelled or bool(_CANCEL.search(self.name))

    def has_tag(self, tag):
        """True when tag (e.g. '#DRR7O' or 'DRR7O') appears as a whole word in the event name or its page link.

        MotorsportReg cuts event names at 50 characters in the API, so a tag at the end of a long name can be lost;
        the page link is checked too because it often keeps it."""
        word = str(tag or '').strip().lstrip('#')
        if not word:
            return False
        in_name = re.compile(r'(?<![A-Za-z0-9])#?' + re.escape(word) + r'(?![A-Za-z0-9])', re.I)
        return bool(in_name.search(self.name) or word.lower() in self.slug.lower().split('-'))


def find_by_tag(events, tag):
    """Events that carry tag (see Event.has_tag), in the order given."""
    return [e for e in events if e.has_tag(tag)]
