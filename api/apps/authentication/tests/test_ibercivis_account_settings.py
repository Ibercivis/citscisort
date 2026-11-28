"""
The configuration signing in with an Ibercivis account rests on, and the one
setting this branch moved.

The setting that moved is the interesting half. Connecting a social login to an
account that already holds the same address used to be switched on for every
provider at once; it is now declared for Google alone. The two cases at the
bottom are what says Google still does exactly what it did, and that the
Ibercivis route does not inherit it.
"""
import time

import jwt
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from . import ibercivis_service as service
from apps.authentication.ibercivis_account import (
    KEPT_CLAIMS,
    SIGNING_ALGORITHMS,
    IbercivisAccountLoginView,
    configured_issuer,
)

User = get_user_model()

SIGN_IN = '/api/auth/ibercivis/'


def google_id_token(*, email, subject='google-subject-1', audience=service.GOOGLE_CLIENT_ID):
    """An ID token as Google's adapter reads one.

    It is not signed with anything in particular, and that is not this test's
    doing: the pinned allauth decodes Google's ID token with
    `verify_signature: False`, on the documented ground that it came back over
    TLS from the token endpoint. So nothing here has to hold Google's keys.
    """
    now = int(time.time())
    return jwt.encode(
        {
            'iss': 'https://accounts.google.com',
            'aud': audience,
            'sub': subject,
            'exp': now + 300,
            'iat': now,
            'email': email,
            'email_verified': True,
        },
        'not-checked-by-the-library',
        algorithm='HS256',
    )


class TheServiceAddressIsConfiguration(TestCase):
    """Nothing about where the service lives is written into the code."""

    @override_settings(**service.SETTINGS)
    def test_the_redirect_uri_the_api_sends_is_the_configured_one(self):
        self.assertEqual(IbercivisAccountLoginView().callback_url, service.REDIRECT_URI)

    @override_settings(IBERCIVIS_ACCOUNT_REDIRECT_URI='http://elsewhere.invalid/callback')
    def test_changing_the_setting_changes_what_the_api_sends(self):
        self.assertEqual(
            IbercivisAccountLoginView().callback_url,
            'http://elsewhere.invalid/callback',
        )

    @override_settings(**service.SETTINGS)
    def test_the_issuer_and_the_client_are_read_from_the_settings(self):
        with service.signing_in() as stand_in:
            response = self.client.post(
                SIGN_IN,
                {'code': 'c', 'code_verifier': 'v', 'nonce': 'the-nonce-the-browser-chose'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(stand_in.discovery_requests, [service.DISCOVERY_URL])
        self.assertEqual(stand_in.token_requests[0]['url'], service.TOKEN_ENDPOINT)

    @override_settings(**{**service.SETTINGS, 'IBERCIVIS_ACCOUNT_ISSUER': service.ISSUER + '/'})
    def test_an_issuer_configured_with_a_trailing_slash_still_signs_people_in(self):
        """The ID token's `iss` carries no trailing slash and the check on it
        is an exact match, so an address pasted with one would refuse every
        arrival — and say only that the token was refused."""
        with service.signing_in():
            response = self.client.post(
                SIGN_IN,
                {'code': 'c', 'code_verifier': 'v', 'nonce': 'the-nonce-the-browser-chose'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 200, response.content)

    def test_the_issuer_the_verification_compares_never_ends_in_a_slash(self):
        self.assertFalse(configured_issuer().endswith('/'))

    @override_settings(IBERCIVIS_ACCOUNT_ISSUER='')
    def test_with_no_service_configured_the_route_answers_404(self):
        response = self.client.post(
            SIGN_IN,
            {'code': 'c', 'code_verifier': 'v', 'nonce': 'n'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 404)

    @override_settings(IBERCIVIS_ACCOUNT_ISSUER='')
    def test_with_no_service_configured_nothing_else_breaks(self):
        """The whole point of the switch: this branch is deployable before
        anybody has the credentials."""
        self.assertEqual(self.client.get('/api/stats/overview/').status_code, 200)
        self.assertEqual(self.client.post('/api/auth/login/').status_code, 400)


class WhatIsStoredIsDecidedHere(TestCase):

    def test_three_claims_are_kept_and_the_rest_dropped(self):
        self.assertEqual(KEPT_CLAIMS, ('sub', 'email', 'email_verified'))

    def test_only_one_signing_algorithm_is_accepted(self):
        self.assertEqual(SIGNING_ALGORITHMS, ('RS256',))

    def test_the_provider_column_is_not_configuration(self):
        """Changing it would orphan every account already stored, so it is a
        constant and this case is what says so out loud."""
        self.assertEqual(settings.IBERCIVIS_ACCOUNT_PROVIDER_ID, 'ibercivis')


class ConnectingByAddressIsGooglesAlone(TestCase):
    """Declared per provider rather than globally, which is this branch's one
    change to a setting that was already there."""

    def test_it_is_off_globally(self):
        self.assertFalse(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION)

    def test_it_is_on_for_google(self):
        # The cases in GoogleSignInIsUnchanged run against this very value:
        # the stand-in copies `settings.py`'s google entry rather than
        # restating it.
        self.assertTrue(
            settings.SOCIALACCOUNT_PROVIDERS['google']['EMAIL_AUTHENTICATION'],
        )

    def test_it_is_not_declared_for_the_ibercivis_route(self):
        declared = settings.SOCIALACCOUNT_PROVIDERS.get('openid_connect', {})
        self.assertNotIn('EMAIL_AUTHENTICATION', declared)


@override_settings(**service.SETTINGS)
class GoogleSignInIsUnchanged(TestCase):
    """Google reaches an account that already holds the address, as it did
    before this branch. Nothing here stubs a network call: the pinned allauth
    reads Google's ID token without fetching anything."""

    def setUp(self):
        self.existing = User.objects.create_user(
            username='existing_abcd1234',
            email='both@example.invalid',
            password='the-password-they-already-had',
        )
        EmailAddress.objects.create(
            user=self.existing,
            email=self.existing.email,
            verified=True,
            primary=True,
        )

    def sign_in_with_google(self, email):
        token = google_id_token(email=email)
        return self.client.post(
            '/api/auth/google/',
            {'access_token': token, 'id_token': token},
            content_type='application/json',
        )

    def test_google_still_reaches_the_account_that_already_holds_the_address(self):
        response = self.sign_in_with_google('both@example.invalid')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            Token.objects.get(key=response.json()['key']).user,
            self.existing,
        )
        self.assertEqual(User.objects.count(), 1)

    def test_google_at_an_address_nobody_holds_still_makes_an_account(self):
        response = self.sign_in_with_google('newcomer@example.invalid')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(User.objects.count(), 2)

    def test_the_ibercivis_route_does_not_reach_it(self):
        """The same address, the other route. This is the contrast the split
        exists for, in one pair of cases."""
        with service.signing_in(email='both@example.invalid'):
            response = self.client.post(
                SIGN_IN,
                {'code': 'c', 'code_verifier': 'v', 'nonce': 'the-nonce-the-browser-chose'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(list(User.objects.all()), [self.existing])
