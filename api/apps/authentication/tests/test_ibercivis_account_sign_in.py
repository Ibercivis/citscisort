"""
Signing in with an Ibercivis account: what it stores, what it refuses, and what
it leaves alone.

The stand-in service in `ibercivis_service.py` signs real ID tokens with a real
RSA key, so every refusal below comes from the verification in
`ibercivis_account.py` rather than from a patched-out check.
"""
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.authtoken.models import Token

from apps.authentication.ibercivis_account import KEPT_CLAIMS
from apps.classifications.models import DailyActivity, UserProfile

from . import ibercivis_service as service

User = get_user_model()

SIGN_IN = '/api/auth/ibercivis/'
NONCE = 'the-nonce-the-browser-chose'
SUBJECT = '9f1b0c7e-0000-4000-8000-000000000001'


def arrival(code='an-authorization-code', nonce=NONCE, verifier='the-verifier-the-browser-kept'):
    return {'code': code, 'code_verifier': verifier, 'nonce': nonce}


@override_settings(**service.SETTINGS)
class ArrivingWithAnIbercivisAccount(TestCase):
    """A person who has no account here yet."""

    def test_an_arrival_is_signed_in_and_answered_with_this_api_s_own_token(self):
        with service.signing_in():
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(response.status_code, 200, response.content)
        key = response.json()['key']
        self.assertEqual(Token.objects.get(key=key).user, User.objects.get())

    def test_the_account_is_keyed_on_the_subject_the_service_sends(self):
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        account = SocialAccount.objects.get()
        self.assertEqual(account.provider, 'ibercivis')
        self.assertEqual(account.uid, SUBJECT)

    def test_the_same_subject_is_the_same_person_even_at_another_address(self):
        """The key is the subject. An address changing at the service does not
        make a second account here, which is what makes it the only key."""
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')
        with service.signing_in(email='renamed@example.invalid'):
            second = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(SocialAccount.objects.count(), 1)

    def test_nothing_about_the_way_the_person_signed_in_is_stored(self):
        """The service may put anything in the token. Three claims are kept."""
        with service.signing_in(extra={
            'identity_provider': 'google',
            'amr': ['pwd'],
            'name': 'A Full Name',
            'preferred_username': 'a-person',
            'voperson_id': f'{SUBJECT}@ibercivis.es',
            'realm_access': {'roles': ['classifier', 'admin']},
        }):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        stored = SocialAccount.objects.get().extra_data
        self.assertEqual(sorted(stored), sorted(KEPT_CLAIMS))

    def test_no_role_the_service_sends_becomes_a_permission_here(self):
        """Roles belong to this project. A role claim is not read, and an
        arrival carrying one is an ordinary account."""
        with service.signing_in(extra={
            'realm_access': {'roles': ['admin']},
            'groups': ['staff'],
        }):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        person = User.objects.get()
        self.assertFalse(person.is_staff)
        self.assertFalse(person.is_superuser)
        self.assertEqual(list(person.groups.all()), [])
        self.assertEqual(list(person.user_permissions.all()), [])

    def test_the_address_is_recorded_as_confirmed_on_the_service_s_word(self):
        with service.signing_in(email='arrival@example.invalid'):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        address = EmailAddress.objects.get()
        self.assertEqual(address.email, 'arrival@example.invalid')
        self.assertTrue(address.verified)

    def test_the_account_has_no_password_of_its_own(self):
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertFalse(User.objects.get().has_usable_password())

    def test_an_arrival_gets_a_username_it_never_has_to_know(self):
        """This project generates usernames and shows them to nobody. Two
        arrivals must not collide on one."""
        with service.signing_in():
            self.client.post(SIGN_IN, arrival(), content_type='application/json')
        with service.signing_in(
            subject='9f1b0c7e-0000-4000-8000-000000000002',
            email='second@example.invalid',
        ):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        usernames = set(User.objects.values_list('username', flat=True))
        self.assertEqual(len(usernames), 2)
        self.assertNotIn('', usernames)

    def test_the_identity_is_read_from_the_id_token_and_userinfo_is_never_called(self):
        with service.signing_in() as stand_in:
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(stand_in.userinfo_was_called)
        self.assertEqual(stand_in.other_gets, [])

    def test_the_code_is_redeemed_with_the_verifier_the_browser_kept(self):
        with service.signing_in() as stand_in:
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        redemption = stand_in.token_requests[0]
        self.assertEqual(redemption['url'], service.TOKEN_ENDPOINT)
        self.assertEqual(redemption['data']['code'], 'an-authorization-code')
        self.assertEqual(redemption['data']['code_verifier'], 'the-verifier-the-browser-kept')
        self.assertEqual(redemption['data']['redirect_uri'], service.REDIRECT_URI)

    def test_the_code_is_redeemed_by_this_api_with_its_own_secret(self):
        """The secret never reaches a browser: it is used here, over the back
        channel, and the browser only ever held the code."""
        with service.signing_in() as stand_in:
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        redemption = stand_in.token_requests[0]
        sent = {redemption['data'].get('client_secret')}
        if redemption['auth'] is not None:
            sent.add(redemption['auth'].password)
        self.assertIn(service.CLIENT_SECRET, sent)


@override_settings(**service.SETTINGS)
class RefusingAnIdTokenThisApiCannotTrust(TestCase):
    """The four refusals the integration is held to, and three more."""

    def assert_refused(self, token_response):
        with service.answering(token_response=token_response) as stand_in:
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(SocialAccount.objects.count(), 0)
        self.assertFalse(stand_in.userinfo_was_called)
        return response

    def test_a_token_signed_with_another_key_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(key=service.UNPUBLISHED_KEY),
        })

    def test_a_token_minted_for_another_application_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(audience='some-other-application'),
        })

    def test_a_token_from_another_issuer_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(issuer='http://not-the-service.invalid/realms/citsci'),
        })

    def test_an_expired_token_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(expires_in=-60),
        })

    def test_a_token_that_belongs_to_another_sign_in_is_refused(self):
        """The nonce. The browser chose one and kept it; a token carrying a
        different one was obtained somewhere else."""
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(nonce='a-nonce-from-another-sign-in'),
        })

    def test_a_token_with_no_nonce_at_all_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(nonce=None),
        })

    def test_an_answer_carrying_no_id_token_is_refused_rather_than_raising(self):
        self.assert_refused({'access_token': 'an-access-token'})

    def test_an_address_the_service_has_not_confirmed_is_refused(self):
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(email_verified=False),
        })

    def test_a_token_signed_with_another_algorithm_is_refused(self):
        """The signing key is published, so a token signed HS256 with that
        public key as the shared secret is the attack `algorithms` closes."""
        self.assert_refused({
            'access_token': 'an-access-token',
            'id_token': service.id_token(key='a-shared-secret', algorithm='HS256'),
        })


@override_settings(**service.SETTINGS)
class RefusingAnythingButACode(TestCase):
    """This endpoint redeems a code it fetched the token for itself. It accepts
    nothing a caller already holds."""

    def test_an_id_token_posted_straight_to_this_endpoint_is_not_accepted(self):
        with service.signing_in():
            response = self.client.post(
                SIGN_IN,
                {'id_token': service.id_token(), 'access_token': 'anything'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(User.objects.count(), 0)

    def test_a_code_with_no_verifier_is_refused_before_anything_leaves(self):
        with service.signing_in() as stand_in:
            response = self.client.post(
                SIGN_IN,
                {'code': 'an-authorization-code', 'nonce': NONCE},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(stand_in.token_requests, [])

    def test_a_code_with_no_nonce_is_refused_before_anything_leaves(self):
        with service.signing_in() as stand_in:
            response = self.client.post(
                SIGN_IN,
                {'code': 'an-authorization-code', 'code_verifier': 'v'},
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(stand_in.token_requests, [])


@override_settings(IBERCIVIS_ACCOUNT_LINKING=True, **service.SETTINGS)
class ArrivingAtAnAddressThisProjectAlreadyHolds(TestCase):
    """Linking an existing account takes an explicit decision."""

    def setUp(self):
        self.existing = User.objects.create_user(
            username='existing_abcd1234',
            email='arrival@example.invalid',
            password='the-password-they-already-had',
        )
        EmailAddress.objects.create(
            user=self.existing,
            email=self.existing.email,
            verified=True,
            primary=True,
        )

    def offer_response(self):
        with service.signing_in(email='Arrival@example.invalid'):
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(response.status_code, 202, response.content)
        return response

    def offer(self):
        return self.offer_response().json()

    def accept(self, offer):
        return self.client.post(
            '/api/auth/ibercivis/link/',
            {'link_ticket': offer['link_ticket'], 'accept': True},
            content_type='application/json',
        )

    def test_accepting_once_signs_in_to_the_same_account_and_keeps_its_profile(self):
        profile = self.existing.classification_profile
        earlier = timezone.now()
        profile.newsletter_opt_in_at = profile.activity_emails_opt_out_at = earlier
        profile.terms_version_accepted = settings.CURRENT_TERMS_VERSION
        profile.privacy_version_accepted = settings.CURRENT_PRIVACY_VERSION
        profile.terms_accepted_at = profile.privacy_accepted_at = earlier
        profile.save()

        response = self.accept(self.offer())

        self.assertEqual(response.status_code, 200, response.content)
        token = Token.objects.get(key=response.json()['key'])
        self.assertEqual(token.user, self.existing, 'signs in to the account that was already here')
        self.assertTrue(token.ibercivis_id_token.id_token, 'keeps the ID token for signing out')

        link = SocialAccount.objects.get(provider='ibercivis', uid=SUBJECT)
        self.assertEqual(link.user, self.existing, 'the Ibercivis account is linked to it')
        self.assertEqual(link.acceptance.terms_version, settings.CURRENT_TERMS_VERSION)
        self.assertEqual(link.acceptance.privacy_version, settings.CURRENT_PRIVACY_VERSION)
        self.assertGreaterEqual(link.acceptance.accepted_at, earlier)

        profile.refresh_from_db()
        self.assertEqual(profile.newsletter_opt_in_at, earlier,
                         'linking keeps the newsletter choice')
        self.assertEqual(profile.activity_emails_opt_out_at, earlier,
                         'linking keeps the activity emails choice')
        self.assertEqual(profile.terms_accepted_at, earlier,
                         'the same terms are not accepted again')
        self.assertEqual(profile.privacy_accepted_at, earlier,
                         'the same policy is not accepted again')

        with service.signing_in():
            again = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(again.status_code, 200, again.content)
        self.assertEqual(
            Token.objects.get(key=again.json()['key']).user, self.existing,
            'the next sign-in goes straight in, with no second offer',
        )

    def test_leaving_without_accepting_changes_nothing(self):
        response = self.offer_response()

        self.assertTrue(response.json()['link_ticket'])
        self.assertNotIn('key', response.json(), 'an offer is not a sign-in')
        self.assertNotIn('sessionid', response.cookies, 'an offer is not a sign-in')
        self.assertFalse(Token.objects.exists())
        self.assertFalse(SocialAccount.objects.exists(), 'nothing is linked until accepted')

        profile = UserProfile.objects.get(user=self.existing)
        self.assertEqual(profile.terms_version_accepted, '', 'an offer records no acceptance')
        self.assertEqual(profile.privacy_version_accepted, '', 'an offer records no acceptance')
        self.existing.refresh_from_db()
        self.assertIsNone(self.existing.last_login, 'an offer does not count as signing in')

    def test_updating_the_profile_keeps_the_previous_legal_record(self):
        profile = self.existing.classification_profile
        earlier = timezone.now()
        profile.terms_version_accepted = 'old-terms'
        profile.privacy_version_accepted = 'old-privacy'
        profile.terms_accepted_at = profile.privacy_accepted_at = earlier
        profile.save()

        self.assertEqual(self.accept(self.offer()).status_code, 200)

        acceptance = SocialAccount.objects.get(uid=SUBJECT).acceptance
        self.assertEqual(acceptance.previous_terms_version, 'old-terms')
        self.assertEqual(acceptance.previous_privacy_version, 'old-privacy')
        self.assertEqual(acceptance.previous_terms_accepted_at, earlier)
        self.assertEqual(acceptance.previous_privacy_accepted_at, earlier)

        profile.refresh_from_db()
        self.assertEqual(profile.terms_version_accepted, settings.CURRENT_TERMS_VERSION)
        self.assertEqual(profile.privacy_version_accepted, settings.CURRENT_PRIVACY_VERSION)

    def test_accepting_current_terms_also_satisfies_the_legal_gate(self):
        offer = self.offer()
        self.assertEqual(offer['terms_version'], settings.CURRENT_TERMS_VERSION)
        self.assertEqual(offer['privacy_version'], settings.CURRENT_PRIVACY_VERSION)
        key = self.accept(offer).json()['key']
        status = self.client.get('/api/auth/legal-status/', HTTP_AUTHORIZATION=f'Token {key}')
        self.assertFalse(status.json()['needs_acceptance'])

    def test_two_accounts_differing_only_in_case_are_refused(self):
        User.objects.create_user(username='other', email='ARRIVAL@example.invalid')
        with service.signing_in():
            result = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(result.status_code, 400, result.content)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(Token.objects.exists())

    def assert_refused(self):
        with service.signing_in():
            result = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(result.status_code, 400, result.content)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(Token.objects.exists())

    def test_an_address_another_account_holds_in_allauths_table_is_refused(self):
        other = User.objects.create_user(username='other', email='other@example.invalid')
        EmailAddress.objects.create(user=other, email='ARRIVAL@example.invalid', verified=False)
        self.assert_refused()

    def test_an_address_only_allauths_table_holds_is_refused(self):
        User.objects.filter(pk=self.existing.pk).update(email='moved@example.invalid')
        self.assert_refused()

    def test_an_inactive_account_is_refused(self):
        User.objects.filter(pk=self.existing.pk).update(is_active=False)
        self.assert_refused()

    def test_confirmation_must_match_the_address_on_this_account(self):
        EmailAddress.objects.update(email='different@example.invalid')
        with service.signing_in():
            result = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(result.status_code, 400, result.content)
        self.assertFalse(SocialAccount.objects.exists())

    def test_confirmation_is_checked_again_when_accepting(self):
        offer = self.offer()
        EmailAddress.objects.update(verified=False)
        self.assertEqual(self.accept(offer).status_code, 400)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(Token.objects.exists())

    def test_an_expired_offer_or_negative_answer_cannot_sign_in(self):
        offer = self.offer()
        result = self.client.post(
            '/api/auth/ibercivis/link/',
            {'link_ticket': offer['link_ticket'], 'accept': False},
            content_type='application/json',
        )
        self.assertEqual(result.status_code, 400)
        with freeze_time(timezone.now() + timezone.timedelta(minutes=6)):
            self.assertEqual(self.accept(offer).status_code, 400)
        self.assertFalse(Token.objects.exists())
        self.assertFalse(SocialAccount.objects.exists())

    def test_another_subject_cannot_take_over_a_linked_account(self):
        self.assertEqual(self.accept(self.offer()).status_code, 200)
        with service.signing_in(subject='different-subject'):
            result = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(result.status_code, 400)
        self.assertEqual(SocialAccount.objects.get().uid, SUBJECT)

    def test_a_ticket_cannot_authorize_new_terms_or_be_reused(self):
        offer = self.offer()
        with override_settings(CURRENT_TERMS_VERSION='next'):
            self.assertEqual(self.accept(offer).status_code, 400)
        self.assertEqual(self.accept({'link_ticket': 'invalid'}).status_code, 400)
        self.assertFalse(Token.objects.exists())
        self.assertEqual(self.accept(offer).status_code, 200)
        self.assertEqual(self.accept(offer).status_code, 400)
        self.assertEqual(SocialAccount.objects.count(), 1)

    @override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}})
    def test_an_existing_token_does_not_log_activity_for_a_declined_offer(self):
        token = Token.objects.create(user=self.existing)
        with service.signing_in():
            result = self.client.post(SIGN_IN, arrival(), content_type='application/json',
                                      HTTP_AUTHORIZATION=f'Token {token.key}')
        self.assertEqual(result.status_code, 202, result.content)
        self.assertFalse(DailyActivity.objects.exists())

    @override_settings(IBERCIVIS_ACCOUNT_LINKING=False)
    def test_the_arrival_is_refused_when_linking_is_off(self):
        with service.signing_in(email='arrival@example.invalid'):
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('Sign in with your password', response.json()['non_field_errors'][0])

    def test_no_second_account_is_made_and_nothing_is_connected(self):
        with service.signing_in(email='arrival@example.invalid'):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(list(User.objects.all()), [self.existing])
        self.assertEqual(SocialAccount.objects.count(), 0)

    def test_the_existing_account_still_signs_in_the_way_it_always_did(self):
        with service.signing_in(email='arrival@example.invalid'):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')

        response = self.client.post(
            '/api/auth/login/',
            {'email': 'arrival@example.invalid', 'password': 'the-password-they-already-had'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            Token.objects.get(key=response.json()['key']).user,
            self.existing,
        )

    def test_an_unconfirmed_address_is_not_connected_either(self):
        """The address this project never confirmed is the one most at risk of
        being connected to whoever arrives holding it."""
        EmailAddress.objects.update(verified=False)

        with service.signing_in(email='arrival@example.invalid'):
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(SocialAccount.objects.count(), 0)


@override_settings(**service.SETTINGS)
class TheLegalStepAnArrivalMeets(TestCase):
    """This project gates every endpoint on the current Terms and Privacy
    versions. A first arrival meets that gate and must be able to pass it."""

    def sign_in(self):
        with service.signing_in():
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['key']

    def test_an_arrival_is_asked_to_accept_and_then_gets_through(self):
        key = self.sign_in()
        headers = {'HTTP_AUTHORIZATION': f'Token {key}'}

        before = self.client.get('/api/auth/legal-status/', **headers)
        self.assertEqual(before.status_code, 200, before.content)
        self.assertTrue(before.json()['needs_acceptance'])

        accepted = self.client.post(
            '/api/auth/accept-legal/',
            {
                'terms_version': before.json()['terms_current_version'],
                'privacy_version': before.json()['privacy_current_version'],
            },
            content_type='application/json',
            **headers,
        )
        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertFalse(accepted.json()['needs_acceptance'])

    def test_before_accepting_a_gated_endpoint_says_so_and_not_something_else(self):
        key = self.sign_in()

        response = self.client.get('/api/profiles/me/', HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.json()['code'], 'legal_acceptance_required')

    def test_the_arrival_gets_a_profile_row_of_its_own(self):
        key = self.sign_in()
        self.client.get('/api/auth/legal-status/', HTTP_AUTHORIZATION=f'Token {key}')

        self.assertEqual(UserProfile.objects.count(), 1)


class WhatTheIntegrationDidNotChange(TestCase):
    """No `override_settings`: these hold on the settings the project ships."""

    def test_anonymous_reading_still_works_and_reaches_no_service(self):
        with service.answering(token_response={}) as stand_in:
            overview = self.client.get('/api/stats/overview/')

        self.assertEqual(overview.status_code, 200, overview.content)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(stand_in.token_requests, [])
        self.assertEqual(stand_in.discovery_requests, [])

    def test_anonymous_use_makes_no_account(self):
        self.client.get('/api/stats/overview/')
        self.client.get('/api/stats/abstracts/')

        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(SocialAccount.objects.count(), 0)

    def test_the_projects_own_sign_in_is_untouched(self):
        person = User.objects.create_user(
            username='someone_abcd1234',
            email='someone@example.invalid',
            password='their-own-password',
        )
        EmailAddress.objects.create(
            user=person, email=person.email, verified=True, primary=True,
        )

        response = self.client.post(
            '/api/auth/login/',
            {'email': 'someone@example.invalid', 'password': 'their-own-password'},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Token.objects.get(key=response.json()['key']).user, person)

    def test_the_registration_endpoint_still_answers(self):
        """Closing the API's registration is a decision for whoever maintains
        this project, and this branch does not take it: the **web** sign-up is
        what closed. This case is here so that closing the endpoint later is a
        deliberate change with a failing test beside it, rather than a silent
        one."""
        response = self.client.post(
            '/api/auth/registration/',
            {
                'email': 'newcomer@example.invalid',
                'password1': 'a-long-enough-password',
                'password2': 'a-long-enough-password',
            },
            content_type='application/json',
        )

        self.assertNotIn(response.status_code, (404, 405), response.content)

    def test_the_google_route_is_still_declared_exactly_as_it_was(self):
        self.assertEqual(reverse('google-login'), '/api/auth/google/')
