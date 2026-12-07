"""
A Django session is signed out `settings.API_TOKEN_LIFETIME` after signing in,
the same limit the API token has (`apps/authentication/tokens.py`).

The admin's sign-in opens such a session, and the `django-rq` dashboard goes
through it. A sign-in with Google or an Ibercivis account opens one too:
allauth signs the account in to Django whatever dj-rest-auth's `SESSION_LOGIN`
says. `SessionAuthentication` accepts any of them in the API.

`SESSION_COOKIE_AGE` alone does not hold the limit. Django sets a session's
expiry again each time it saves the session, to `SESSION_COOKIE_AGE` from that
moment, so any request that writes to the session moves the end forward.

So the session keeps the moment it was first seen signed in, and a request
that arrives after the limit is signed out before the view runs. The request
that signs in is the first to see the session signed in, so that moment is the
sign-in, whichever way it came in, with no signal to connect. A session signed
in before this existed gets its moment at its next request instead.

Signing in again as the same account keeps the moment, as a sign-in keeps a
token that is still accepted. Signing in as somebody else empties the session,
so the clock starts again.
"""
from django.contrib.auth import SESSION_KEY, logout
from django.utils import timezone

from .tokens import expiry_cutoff

SIGNED_IN_AT = 'signed_in_at'


class SessionLifetimeMiddleware:
    """Signs a session out `API_TOKEN_LIFETIME` after it was signed in.

    It comes after `AuthenticationMiddleware`: `logout()` replaces the
    `request.user` that one set.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._is_signed_in(request) and self._has_expired(request.session):
            logout(request)

        response = self.get_response(request)

        if self._is_signed_in(request) and SIGNED_IN_AT not in request.session:
            request.session[SIGNED_IN_AT] = timezone.now().timestamp()
        return response

    @staticmethod
    def _is_signed_in(request):
        return SESSION_KEY in request.session

    @staticmethod
    def _has_expired(session):
        signed_in_at = session.get(SIGNED_IN_AT)
        return signed_in_at is not None and signed_in_at <= expiry_cutoff().timestamp()
