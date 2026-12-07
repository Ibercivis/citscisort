"""
How long an API token is accepted, and what signing in does once it is not.

A token is accepted for ten hours from the sign-in that created it, and then
answered 401 on every endpoint. Signing in again, by any way in, replaces an
expired token with a new one; signing in while the token is still accepted
keeps it, so the person's other browsers stay signed in.
"""
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.classifications.models import DailyActivity

from . import ibercivis_service as service

User = get_user_model()

WHO_AM_I = '/api/auth/user/'
PASSWORD_SIGN_IN = '/api/auth/login/'
IBERCIVIS_SIGN_IN = '/api/auth/ibercivis/'
SIGN_OUT = '/api/auth/logout/'

JUST_EXPIRED = timedelta(hours=10, seconds=1)
NEARLY_EXPIRED = timedelta(hours=9, minutes=59)


def signed_in_ago(key, age):
    """The token as it stands `age` after the sign-in that created it."""
    Token.objects.filter(key=key).update(created=timezone.now() - age)


def someone_with_a_password():
    person = User.objects.create_user(
        username='someone_abcd1234',
        email='someone@example.invalid',
        password='their-own-password',
    )
    EmailAddress.objects.create(user=person, email=person.email, verified=True, primary=True)
    return person


class AnAgedToken(TestCase):

    def setUp(self):
        cache.clear()
        self.person = someone_with_a_password()
        self.key = Token.objects.create(user=self.person).key

    def test_ten_hours_and_a_second_old_is_refused_and_records_no_activity(self):
        signed_in_ago(self.key, JUST_EXPIRED)

        response = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {self.key}')

        self.assertEqual(response.status_code, 401, response.content)
        self.assertFalse(DailyActivity.objects.filter(user=self.person).exists())

    def test_nearly_ten_hours_old_is_accepted(self):
        signed_in_ago(self.key, NEARLY_EXPIRED)

        response = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {self.key}')

        self.assertEqual(response.status_code, 200, response.content)


class SigningInWithAPassword(TestCase):

    def setUp(self):
        someone_with_a_password()

    def sign_in(self):
        response = self.client.post(
            PASSWORD_SIGN_IN,
            {'email': 'someone@example.invalid', 'password': 'their-own-password'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['key']

    def test_after_expiry_gives_a_new_token_that_is_accepted(self):
        expired = self.sign_in()
        signed_in_ago(expired, JUST_EXPIRED)

        fresh = self.sign_in()

        self.assertNotEqual(fresh, expired)
        response = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {fresh}')
        self.assertEqual(response.status_code, 200, response.content)

    def test_while_the_token_is_accepted_gives_the_same_token(self):
        """A new token would sign the person out of every other browser."""
        first = self.sign_in()
        signed_in_ago(first, NEARLY_EXPIRED)

        self.assertEqual(self.sign_in(), first)


@override_settings(**service.SETTINGS)
class SigningInWithAnIbercivisAccount(TestCase):

    def sign_in(self, **token_kwargs):
        """Sign in, and return this API's key and the ID token it was given."""
        id_token = service.id_token(**token_kwargs)
        with service.answering(token_response={
            'access_token': 'an-access-token',
            'id_token': id_token,
            'expires_in': 300,
        }):
            response = self.client.post(IBERCIVIS_SIGN_IN, {
                'code': 'an-authorization-code',
                'code_verifier': 'the-verifier-the-browser-kept',
                'nonce': 'the-nonce-the-browser-chose',
            }, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['key'], id_token

    def test_after_expiry_gives_a_new_token_that_signs_out_as_before(self):
        expired, _ = self.sign_in()
        signed_in_ago(expired, JUST_EXPIRED)

        fresh, latest = self.sign_in(extra={'sid': 'the-second-session'})

        self.assertNotEqual(fresh, expired)
        response = self.client.get(WHO_AM_I, HTTP_AUTHORIZATION=f'Token {fresh}')
        self.assertEqual(response.status_code, 200, response.content)

        with service.answering(token_response={}):
            signed_out = self.client.post(SIGN_OUT, HTTP_AUTHORIZATION=f'Token {fresh}')
        self.assertEqual(signed_out.status_code, 200, signed_out.content)
        hint = parse_qs(urlsplit(signed_out.json()['redirect_url']).query)['id_token_hint']
        self.assertEqual(hint, [latest])
