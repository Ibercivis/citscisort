"""A first Ibercivis sign-in to an existing CitSciSort account."""
import base64
import json
import time

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.crypto import salted_hmac
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.classifications.models import UserProfile

from .models import IbercivisLinkAcceptance


UNAVAILABLE = 'This account cannot be linked. Please contact CitSciSort for help.'


def existing_account(email):
    """Both tables must agree on one active owner, even across case variants."""
    users = list(get_user_model().objects.filter(email__iexact=email)[:2])
    addresses = EmailAddress.objects.filter(email__iexact=email)
    if not users and not addresses.exists():
        return None
    if not settings.IBERCIVIS_ACCOUNT_LINKING or len(users) != 1:
        raise ValidationError(UNAVAILABLE)
    user = users[0]
    if (not user.is_active
            or not addresses.filter(user=user, verified=True).exists()
            or addresses.exclude(user=user).exists()
            or SocialAccount.objects.filter(
                user=user, provider=settings.IBERCIVIS_ACCOUNT_PROVIDER_ID,
            ).exists()):
        raise ValidationError(UNAVAILABLE)
    return user


def ticket_cipher():
    # Keep the ID token for sign-out without exposing it to React or writing
    # a pending sign-in. A different worker may receive the answer.
    key = salted_hmac('authentication.account_link', settings.IBERCIVIS_ACCOUNT_ISSUER,
                      algorithm='sha256').digest()
    return Fernet(base64.urlsafe_b64encode(key))


def legal_versions():
    return {
        'terms_version': settings.CURRENT_TERMS_VERSION,
        'privacy_version': settings.CURRENT_PRIVACY_VERSION,
    }


class LinkRequired(Exception):
    """Stop allauth before it signs in or creates an account."""

    def __init__(self, user, claims, id_token, expires):
        pending = {
            'user_id': user.pk, 'claims': claims, 'id_token': id_token,
            'expires': expires, **legal_versions(),
        }
        self.offer = {
            'link_ticket': ticket_cipher().encrypt(json.dumps(pending).encode()).decode(),
            'email': claims['email'],
            **legal_versions(),
        }


class AcceptLinkSerializer(serializers.Serializer):
    link_ticket = serializers.CharField(write_only=True)
    accept = serializers.BooleanField(write_only=True)

    def validate(self, attrs):
        if not attrs['accept'] or not settings.IBERCIVIS_ACCOUNT_LINKING:
            raise ValidationError(UNAVAILABLE)
        try:
            pending = json.loads(ticket_cipher().decrypt(attrs['link_ticket'].encode(), ttl=300))
        except InvalidToken as error:
            raise ValidationError(UNAVAILABLE) from error
        if time.time() >= pending['expires'] or any(
            pending[key] != value for key, value in legal_versions().items()
        ):
            raise ValidationError('Please sign in again to review the current terms.')

        # Lock the original owner before rechecking both tables. Another
        # browser may already have linked this account while the page was open.
        user = get_user_model().objects.select_for_update().filter(pk=pending['user_id']).first()
        claims = pending['claims']
        if not user or existing_account(claims['email']) != user:
            raise ValidationError(UNAVAILABLE)
        account = SocialAccount.objects.create(
            user=user, provider=settings.IBERCIVIS_ACCOUNT_PROVIDER_ID,
            uid=claims['sub'], extra_data=claims,
        )
        acceptance = IbercivisLinkAcceptance.objects.create(account=account, **legal_versions())

        # Keep the original dates for versions already accepted.
        profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
        changed = []
        if profile.terms_version_accepted != acceptance.terms_version:
            profile.terms_version_accepted = acceptance.terms_version
            profile.terms_accepted_at = acceptance.accepted_at
            changed.extend(['terms_version_accepted', 'terms_accepted_at'])
        if profile.privacy_version_accepted != acceptance.privacy_version:
            profile.privacy_version_accepted = acceptance.privacy_version
            profile.privacy_accepted_at = acceptance.accepted_at
            changed.extend(['privacy_version_accepted', 'privacy_accepted_at'])
        if changed:
            profile.save(update_fields=changed)
        self.context['request'].ibercivis_id_token = pending['id_token']
        return {'user': user}
