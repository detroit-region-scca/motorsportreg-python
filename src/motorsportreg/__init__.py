"""A small, dependency-free Python client for the MotorsportReg REST API (https://api.motorsportreg.com/).

Not made or endorsed by MotorsportReg. Use of their API is subject to their approval and terms.
"""
__version__ = '0.1.0'

from .auth import BasicAuth, OAuth1, authorize_url  # noqa: E402
from .client import Client  # noqa: E402
from .errors import AuthError, MotorsportRegError, NotFound  # noqa: E402
from .models import Event, Venue, clean_event_url, find_by_tag  # noqa: E402

__all__ = ['Client', 'BasicAuth', 'OAuth1', 'authorize_url', 'Event', 'Venue', 'find_by_tag', 'clean_event_url',
           'MotorsportRegError', 'AuthError', 'NotFound', '__version__']
