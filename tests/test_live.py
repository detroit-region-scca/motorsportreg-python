"""One read of a real public calendar. Skipped unless MSR_LIVE=1 (CI and offline runs stay quiet)."""
import os

import pytest

from motorsportreg import Client

pytestmark = pytest.mark.skipif(os.environ.get('MSR_LIVE') != '1', reason='set MSR_LIVE=1 to call the real API')

SCCA_DETROIT = '85F4C75E-1D72-822B-79AE5F3DAFA10C44'


def test_public_calendar():
    events = Client().organization_calendar(SCCA_DETROIT, archive=True, start='2025-01-01')
    assert events and all(e.start and e.url.startswith('https://www.motorsportreg.com/events/') for e in events)
