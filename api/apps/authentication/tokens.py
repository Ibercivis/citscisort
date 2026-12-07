"""
How long this API's token is accepted.

A token is accepted for `settings.API_TOKEN_LIFETIME`, counted from the sign-in
that created it, and refused after that. Django REST framework's own token
never expires, so a browser left signed in on a shared computer would stay
signed in until somebody signed out of it.

- `ExpiringTokenAuthentication` refuses a token past its lifetime.
- `create_token` is what every sign-in uses to get a token. It replaces an
  expired one, which would otherwise be handed back and refused, leaving the
  person unable to sign in again.

A sign-in while the token is still accepted keeps it, as before. Replacing it
would sign the person out of every other browser. So a later sign-in can get a
token with less time left than a full lifetime.
"""
from django.conf import settings
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import TokenAuthentication


def expired_before():
    """A token created at or before this moment is no longer accepted."""
    return timezone.now() - settings.API_TOKEN_LIFETIME


class ExpiringTokenAuthentication(TokenAuthentication):
    """DRF's token authentication, refusing a token past its lifetime."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if token.created <= expired_before():
            raise exceptions.AuthenticationFailed('Token has expired.')
        return user, token


def create_token(token_model, user, serializer):
    """dj-rest-auth's `TOKEN_CREATOR`: the person's token, new if theirs expired.

    dj-rest-auth's own creator is `get_or_create(user=user)`, which would hand
    back an expired token. Deleting it first also deletes whatever hangs off it,
    which belonged to the sign-in that expired.
    """
    token_model.objects.filter(user=user, created__lte=expired_before()).delete()
    token, _ = token_model.objects.get_or_create(user=user)
    return token
