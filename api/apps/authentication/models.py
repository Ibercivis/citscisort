from django.db import models
from rest_framework.authtoken.models import Token


class IbercivisIdToken(models.Model):
    """The ID token of the last Ibercivis sign-in, kept for signing out.

    Read by `IbercivisAccountLogoutView` and `admin_logout` in
    `ibercivis_account.py`, and by nothing else: the account's details were
    taken out of it at sign-in.

    It hangs off the API token rather than the user, so it goes when the token
    goes — at sign-out, and anywhere else a token is deleted. The Django session
    of each browser keeps a copy of its own sign-in's, which `admin_logout`
    reads first: a sign-out in another browser deletes this row.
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
    previous_terms_version = models.CharField(max_length=50, blank=True)
    previous_privacy_version = models.CharField(max_length=50, blank=True)
    previous_terms_accepted_at = models.DateTimeField(null=True)
    previous_privacy_accepted_at = models.DateTimeField(null=True)

    @classmethod
    def record(cls, account, profile, *, terms_version, privacy_version):
        acceptance = cls.objects.create(
            account=account, terms_version=terms_version, privacy_version=privacy_version,
            previous_terms_version=profile.terms_version_accepted,
            previous_privacy_version=profile.privacy_version_accepted,
            previous_terms_accepted_at=profile.terms_accepted_at,
            previous_privacy_accepted_at=profile.privacy_accepted_at,
        )
        # Keep the original dates for versions already accepted.
        changed = []
        if profile.terms_version_accepted != terms_version:
            profile.terms_version_accepted = terms_version
            profile.terms_accepted_at = acceptance.accepted_at
            changed.extend(['terms_version_accepted', 'terms_accepted_at'])
        if profile.privacy_version_accepted != privacy_version:
            profile.privacy_version_accepted = privacy_version
            profile.privacy_accepted_at = acceptance.accepted_at
            changed.extend(['privacy_version_accepted', 'privacy_accepted_at'])
        if changed:
            profile.save(update_fields=changed)
