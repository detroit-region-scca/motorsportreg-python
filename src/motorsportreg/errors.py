"""Errors raised by the client."""


class MotorsportRegError(Exception):
    """A request to the MotorsportReg API failed.

    status is the HTTP status code (None when the server could not be reached) and body the start of the response.
    """

    def __init__(self, message, status=None, body=''):
        super().__init__(message)
        self.status = status
        self.body = body


class AuthError(MotorsportRegError):
    """401 or 403: the resource needs credentials, or the ones given are not allowed to see it."""


class NotFound(MotorsportRegError):
    """404: no such resource."""
