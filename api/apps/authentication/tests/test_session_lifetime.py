"""
A Django session past `API_TOKEN_LIFETIME`, counted from signing in.

The rule itself is in `apps/authentication/session_lifetime.py`. freezegun
moves the clock for the session store's own expiry as well, so these cases see
what a browser would.

Where a case saves the session on every request, it is because every save is
the moment Django counts the session's expiry from again. Without the saves the
store would expire the session by itself, and the case would not need the rule.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from freezegun import freeze_time

from apps.authentication.session_lifetime import SIGNED_IN_AT

from . import ibercivis_service as service

User = get_user_model()

ADMIN = '/admin/'
ADMIN_SIGN_IN = '/admin/login/'
WHO_AM_I = '/api/auth/user/'
IBERCIVIS_SIGN_IN = '/api/auth/ibercivis/'
PASSWORD = 'their-own-password'

SIGNED_IN = '2026-12-07 08:00:00'
TEN_HOURS = timedelta(hours=10)
NEARLY_TEN_HOURS = TEN_HOURS - timedelta(minutes=1)


class SessionCase(TestCase):

    def assertTheApiTakesTheSessionUntilTenHoursAndNotAfter(self, clock):
        """Called just after signing in, with a request every hour in between."""
        for _ in range(9):
            clock.tick(timedelta(hours=1))
            self.assertEqual(self.client.get(WHO_AM_I).status_code, 200)
        clock.tick(timedelta(hours=1))

        self.assertEqual(self.client.get(WHO_AM_I).status_code, 401)


class AnAdminSession(SessionCase):

    def setUp(self):
        self.staff = User.objects.create_user(
            username='staff_abcd1234',
            email='staff@example.invalid',
            password=PASSWORD,
            is_staff=True,
            is_superuser=True,
        )

    def sign_in(self):
        response = self.client.post(
            ADMIN_SIGN_IN,
            {'username': self.staff.email, 'password': PASSWORD, 'next': ADMIN},
        )
        self.assertRedirects(response, ADMIN)

    def assertSignedIn(self):
        self.assertEqual(self.client.get(ADMIN).status_code, 200)

    def assertSignedOut(self):
        self.assertRedirects(
            self.client.get(ADMIN), f'{ADMIN_SIGN_IN}?next={ADMIN}',
        )

    def test_a_minute_short_of_ten_hours_is_still_signed_in(self):
        with freeze_time(SIGNED_IN) as clock:
            self.sign_in()

            clock.tick(NEARLY_TEN_HOURS)

            self.assertSignedIn()

    def test_ten_hours_after_signing_in_is_signed_out(self):
        with freeze_time(SIGNED_IN) as clock:
            self.sign_in()

            clock.tick(TEN_HOURS)

            self.assertSignedOut()

    @override_settings(SESSION_SAVE_EVERY_REQUEST=True)
    def test_requests_that_save_the_session_do_not_make_it_last_longer(self):
        with freeze_time(SIGNED_IN) as clock:
            self.sign_in()

            for _ in range(9):
                clock.tick(timedelta(hours=1))
                self.assertSignedIn()
            clock.tick(timedelta(hours=1))

            self.assertSignedOut()

    @override_settings(SESSION_SAVE_EVERY_REQUEST=True)
    def test_the_api_takes_the_session_until_ten_hours_and_not_after(self):
        with freeze_time(SIGNED_IN) as clock:
            self.sign_in()

            self.assertTheApiTakesTheSessionUntilTenHoursAndNotAfter(clock)

    def test_a_session_signed_in_before_this_rule_ends_ten_hours_after_its_next_request(self):
        with freeze_time(SIGNED_IN) as clock:
            # As it was saved then: Django's default of two weeks, and no note
            # of when it was signed in. `force_login` goes round the middleware.
            with override_settings(SESSION_COOKIE_AGE=60 * 60 * 24 * 14):
                self.client.force_login(self.staff)
            self.assertNotIn(SIGNED_IN_AT, self.client.session)

            clock.tick(timedelta(days=3))
            self.assertSignedIn()
            clock.tick(TEN_HOURS)

            self.assertSignedOut()


@override_settings(**service.SETTINGS)
class AnIbercivisAccountSession(SessionCase):
    """The session this sign-in opens beside the token. The module says why."""

    @override_settings(SESSION_SAVE_EVERY_REQUEST=True)
    def test_the_api_takes_the_session_until_ten_hours_and_not_after(self):
        with freeze_time(SIGNED_IN) as clock:
            with service.signing_in():
                signed_in = self.client.post(IBERCIVIS_SIGN_IN, {
                    'code': 'an-authorization-code',
                    'code_verifier': 'the-verifier-the-browser-kept',
                    'nonce': 'the-nonce-the-browser-chose',
                }, content_type='application/json')
            self.assertEqual(signed_in.status_code, 200, signed_in.content)

            self.assertTheApiTakesTheSessionUntilTenHoursAndNotAfter(clock)
