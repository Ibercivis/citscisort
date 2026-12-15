"""
`manage.py end_every_sign_in`: signs everybody out, once the setting has closed
every other way in.
"""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from . import ibercivis_service as service
from .test_ibercivis_account_only import PASSWORD, a_person
from .test_ibercivis_account_sign_in import SIGN_IN, arrival

User = get_user_model()

@override_settings(**service.SETTINGS)
class EndingEverySignIn(TestCase):
    """`manage.py end_every_sign_in`: every API token and every session issued
    before it, refused after it."""

    def setUp(self):
        self.person = a_person()
        self.staff = a_person('staff@example.invalid', is_staff=True)

    def signed_in_with_a_password(self):
        response = self.client.post(
            '/api/auth/login/',
            {'email': 'someone@example.invalid', 'password': PASSWORD},
            content_type='application/json',
        )
        return response.json()['key']

    def end_every_sign_in(self):
        out = StringIO()
        call_command('end_every_sign_in', stdout=out)
        return out.getvalue()

    def test_an_api_token_issued_before_is_refused_after(self):
        key = self.signed_in_with_a_password()
        with override_settings(IBERCIVIS_ACCOUNT_ONLY=True):
            self.end_every_sign_in()

            response = self.client.get('/api/auth/user/', HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(response.status_code, 401, response.content)

    def test_a_session_opened_before_is_refused_after(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        with override_settings(IBERCIVIS_ACCOUNT_ONLY=True):
            self.end_every_sign_in()

            response = self.client.get('/admin/')

        self.assertEqual(response.status_code, 302)

    def test_an_ibercivis_sign_in_after_it_gets_a_token_that_works(self):
        with override_settings(IBERCIVIS_ACCOUNT_ONLY=True):
            self.end_every_sign_in()
            with service.signing_in(email='newcomer@example.invalid'):
                response = self.client.post(
                    SIGN_IN, arrival(),
                    content_type='application/json',
                )
            key = response.json()['key']

            self.assertEqual(
                self.client.get('/api/auth/user/', HTTP_AUTHORIZATION=f'Token {key}').status_code,
                200,
            )

    def test_it_refuses_to_run_while_the_other_ways_in_are_open(self):
        """Ending every sign-in first would leave a moment in which somebody
        signs in with a password and keeps a token that survives."""
        key = self.signed_in_with_a_password()

        with self.assertRaises(CommandError):
            self.end_every_sign_in()

        self.assertTrue(Token.objects.filter(key=key).exists())

    def test_no_password_is_touched(self):
        before = User.objects.get(pk=self.person.pk).password
        with override_settings(IBERCIVIS_ACCOUNT_ONLY=True):
            self.end_every_sign_in()

        self.assertEqual(User.objects.get(pk=self.person.pk).password, before)
