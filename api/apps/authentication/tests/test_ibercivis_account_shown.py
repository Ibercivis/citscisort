"""
The account page shows which Ibercivis account this one is signed in with, so
a person can tell it apart from another of theirs. Only to its owner: it is in
`/api/profiles/me/` and in no profile somebody else can read.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from . import ibercivis_service as service
from .test_ibercivis_account_sign_in import SIGN_IN, SUBJECT, arrival

User = get_user_model()

ME = '/api/profiles/me/'


def accept_current_terms(user):
    profile = user.classification_profile
    profile.terms_version_accepted = settings.CURRENT_TERMS_VERSION
    profile.privacy_version_accepted = settings.CURRENT_PRIVACY_VERSION
    profile.save()


@override_settings(**service.SETTINGS)
class TheIbercivisAccountOnTheAccountPage(TestCase):

    def me(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        return self.client.get(ME, HTTP_AUTHORIZATION=f'Token {token.key}')

    def test_an_account_signed_in_with_ibercivis_is_shown_its_ibercivis_account(self):
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')
        user = User.objects.get()
        accept_current_terms(user)

        response = self.me(user)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['ibercivis_account_id'], SUBJECT)

    def test_an_account_with_no_ibercivis_account_is_shown_none(self):
        user = User.objects.create_user(
            username='ada', email='ada@example.invalid', password='a-password-here',
        )
        accept_current_terms(user)

        response = self.me(user)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(response.json()['ibercivis_account_id'])

    def test_a_profile_read_by_staff_does_not_carry_it(self):
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')
        person = User.objects.get()
        staff = User.objects.create_user(
            username='elena', email='elena@example.invalid', password='a-password-here',
            is_staff=True,
        )
        accept_current_terms(staff)
        token, _ = Token.objects.get_or_create(user=staff)

        response = self.client.get(
            f'/api/profiles/{person.classification_profile.pk}/',
            HTTP_AUTHORIZATION=f'Token {token.key}',
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotIn('ibercivis_account_id', response.json())
