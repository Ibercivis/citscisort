from django.db import models
from rest_framework.authtoken.models import Token


class IbercivisIdToken(models.Model):
    """The ID token of the last Ibercivis sign-in, kept for signing out.

    Read by `IbercivisAccountLogoutView` in `ibercivis_account.py`, and by
    nothing else: the account's details were taken out of it at sign-in.

    It hangs off the API token rather than the user, so it goes when the token
    goes — at sign-out, and anywhere else a token is deleted.
    """
    token = models.OneToOneField(
        Token,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='ibercivis_id_token',
    )
    id_token = models.TextField()


class IbercivisLinkAcceptance(models.Model):
    """Terms shown when linking, independent of later profile updates."""
    account = models.OneToOneField(
        'socialaccount.SocialAccount', on_delete=models.CASCADE,
        primary_key=True, related_name='acceptance',
    )
    terms_version = models.CharField(max_length=50)
    privacy_version = models.CharField(max_length=50)
    accepted_at = models.DateTimeField(auto_now_add=True)
