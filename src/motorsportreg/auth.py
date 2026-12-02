"""Ways to sign in to the MotorsportReg API.

MotorsportReg supports two:

* BasicAuth: an organization administrator's own username and password. Meant for in-house scripts.
* OAuth1: three-legged OAuth 1.0a (RFC 5849, HMAC-SHA1) on behalf of a user who authorized your application.
  Register the application with MotorsportReg to get a consumer key and secret.

Both are objects with one method, headers(method, url, params) -> dict, so you can pass your own.
"""
import base64
import hashlib
import hmac
import secrets
import time
import urllib.parse

AUTHORIZE_URL = 'https://www.motorsportreg.com/index.cfm/event/oauth'


class BasicAuth:
    def __init__(self, username, password):
        self.username = username
        self.password = password

    def headers(self, method, url, params):
        token = base64.b64encode(f'{self.username}:{self.password}'.encode()).decode()
        return {'Authorization': f'Basic {token}'}

    def __repr__(self):
        return f'BasicAuth({self.username!r}, ***)'


def _q(value):
    """Percent-encode per RFC 5849 section 3.6 (unreserved characters only are left alone)."""
    return urllib.parse.quote(str(value), safe='-._~')


def signature_base_string(method, url, params):
    """RFC 5849 section 3.4.1. params is a list of (name, value) pairs: query and oauth_* parameters together."""
    parts = urllib.parse.urlsplit(url)
    scheme, host = parts.scheme.lower(), parts.hostname.lower()
    port = parts.port
    netloc = host if port in (None, 80 if scheme == 'http' else 443) else f'{host}:{port}'
    base_url = f'{scheme}://{netloc}{parts.path or "/"}'
    pairs = sorted((_q(k), _q(v)) for k, v in params)
    normalized = '&'.join(f'{k}={v}' for k, v in pairs)
    return '&'.join([method.upper(), _q(base_url), _q(normalized)])


def sign_hmac_sha1(base_string, consumer_secret, token_secret=''):
    key = f'{_q(consumer_secret)}&{_q(token_secret or "")}'.encode()
    return base64.b64encode(hmac.new(key, base_string.encode(), hashlib.sha1).digest()).decode()


class OAuth1:
    """OAuth 1.0a request signing. token/token_secret are empty while getting a request token."""

    def __init__(self, consumer_key, consumer_secret, token='', token_secret='', *, verifier='', callback='',
                 nonce=None, timestamp=None):
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.token = token
        self.token_secret = token_secret
        self.verifier = verifier
        self.callback = callback
        self._nonce = nonce          # fixed values are for tests only
        self._timestamp = timestamp

    def oauth_params(self):
        p = {
            'oauth_consumer_key': self.consumer_key,
            'oauth_nonce': self._nonce or secrets.token_hex(16),
            'oauth_signature_method': 'HMAC-SHA1',
            'oauth_timestamp': str(self._timestamp or int(time.time())),
            'oauth_version': '1.0',
        }
        if self.token:
            p['oauth_token'] = self.token
        if self.verifier:
            p['oauth_verifier'] = self.verifier
        if self.callback:
            p['oauth_callback'] = self.callback
        return p

    def headers(self, method, url, params):
        oauth = self.oauth_params()
        query = urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True)
        all_params = list(query) + [(k, '' if v is None else v) for k, v in (params or {}).items()] + list(oauth.items())
        bare_url = urllib.parse.urlunsplit(urllib.parse.urlsplit(url)._replace(query='', fragment=''))
        oauth['oauth_signature'] = sign_hmac_sha1(signature_base_string(method, bare_url, all_params),
                                                  self.consumer_secret, self.token_secret)
        header = ', '.join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))
        return {'Authorization': f'OAuth {header}'}

    def __repr__(self):
        return f'OAuth1({self.consumer_key!r}, token={self.token!r})'


def authorize_url(request_token):
    """Where to send the user to approve your application, after Client.request_token()."""
    return f'{AUTHORIZE_URL}?{urllib.parse.urlencode({"oauth_token": request_token})}'
