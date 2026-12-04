"""
Signing out of an account that signed in with Ibercivis.

The sign-out deletes this API's token, as it always has, and answers with the
address the browser visits next: the Ibercivis sign-in service's own sign-out,
carrying the ID token of the sign-in as `id_token_hint` so the service ends its
session without asking, and this project's home page as the way back.
"""
from urllib.parse import parse_qs, urlsplit

from unittest.mock import patch

import requests
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import ibercivis_service as service

User = get_user_model()

SIGN_IN = '/api/auth/ibercivis/'
SIGN_OUT = '/api/auth/logout/'
WHO_AM_I = '/api/auth/user/'
HOME = 'http://localhost:3020'
NONCE = 'the-nonce-the-browser-chose'

#: The providers with the Ibercivis entry taken out, as `settings.py` declares
#: them when no issuer is configured.
PROVIDERS_WITHOUT_IBERCIVIS = {
    name: entry
    for name, entry in service.SETTINGS['SOCIALACCOUNT_PROVIDERS'].items()
    if name != 'openid_connect'
}


def arrival():
    return {
        'code': 'an-authorization-code',
        'code_verifier': 'the-verifier-the-browser-kept',
        'nonce': NONCE,
    }


@override_settings(FRONTEND_URL=HOME, **service.SETTINGS)
class SigningOutOfAnIbercivisAccount(TestCase):

    def sign_in(self, **token_kwargs):
        """Sign in, and return this API's key and the ID token it was given."""
        id_token = service.id_token(**token_kwargs)
        with service.answering(token_response={
            'access_token': 'an-access-token',
            'id_token': id_token,
            'expires_in': 300,
        }):
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['key'], id_token

    def sign_out(self, key):
        with service.answering(token_response={}):
            return self.client.post(SIGN_OUT, HTTP_AUTHORIZATION=f'Token {key}')

    def test_the_answer_is_the_service_s_sign_out_with_this_sign_in_s_id_token(self):
        key, id_token = self.sign_in()

        response = self.sign_out(key)

        self.assertEqual(response.status_code, 200, response.content)
        address = urlsplit(response.json()['redirect_url'])
        self.assertEqual(
            f'{address.scheme}://{address.netloc}{address.path}',
            service.END_SESSION_ENDPOINT,
        )
        self.assertEqual(parse_qs(address.query), {
            'id_token_hint': [id_token],
            'post_logout_redirect_uri': [HOME],
        })

    def test_this_api_s_own_token_stops_working(self):
        key, _ = self.sign_in()

        self.sign_out(key)

        response = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {key}')
        self.assertEqual(response.status_code, 401)

    def test_the_id_token_handed_back_is_the_latest_sign_in_s(self):
        """One API token per person, so one ID token: a second sign-in, in
        another browser or this one, replaces the first one's."""
        self.sign_in()
        key, latest = self.sign_in(extra={'sid': 'the-second-session'})

        response = self.sign_out(key)

        hint = parse_qs(urlsplit(response.json()['redirect_url']).query)['id_token_hint']
        self.assertEqual(hint, [latest])

    def test_the_way_back_is_the_home_page_without_a_trailing_slash(self):
        """The service compares it exactly against the one address it accepts."""
        key, _ = self.sign_in()

        with override_settings(FRONTEND_URL=f'{HOME}/'):
            response = self.sign_out(key)

        back = parse_qs(urlsplit(response.json()['redirect_url']).query)['post_logout_redirect_uri']
        self.assertEqual(back, [HOME])

    def test_a_service_that_cannot_be_reached_still_leaves_this_api_signed_out(self):
        key, _ = self.sign_in()

        with patch(
            'allauth.socialaccount.providers.openid_connect.views.requests.get',
            side_effect=requests.ConnectionError('the service is down'),
        ), self.assertLogs('apps.authentication.ibercivis_account', 'WARNING'):
            response = self.client.post(SIGN_OUT, HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotIn('redirect_url', response.json())
        still = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {key}')
        self.assertEqual(still.status_code, 401)

    def test_a_service_switched_off_since_the_sign_in_is_not_sent_to(self):
        key, _ = self.sign_in()

        with override_settings(
            IBERCIVIS_ACCOUNT_ISSUER='',
            SOCIALACCOUNT_PROVIDERS=PROVIDERS_WITHOUT_IBERCIVIS,
        ):
            response = self.client.post(SIGN_OUT, HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotIn('redirect_url', response.json())


@override_settings(FRONTEND_URL=HOME, **service.SETTINGS)
class SigningOutOfAnAccountWithAPassword(TestCase):
    """Signing out of any other account is what it was."""

    def test_it_is_answered_as_before_and_the_service_is_not_contacted(self):
        person = User.objects.create_user(
            username='someone_abcd1234',
            email='someone@example.invalid',
            password='their-own-password',
        )
        EmailAddress.objects.create(
            user=person, email=person.email, verified=True, primary=True,
        )
        key = self.client.post(
            '/api/auth/login/',
            {'email': 'someone@example.invalid', 'password': 'their-own-password'},
            content_type='application/json',
        ).json()['key']

        with service.answering(token_response={}) as requests_made:
            response = self.client.post(SIGN_OUT, HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(list(response.json()), ['detail'])
        self.assertEqual(requests_made.discovery_requests, [])
        still = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {key}')
        self.assertEqual(still.status_code, 401)
