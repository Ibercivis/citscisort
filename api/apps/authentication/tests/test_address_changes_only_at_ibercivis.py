"""
With `IBERCIVIS_ACCOUNT_ONLY` on, a person changes their email address only in
their Ibercivis account, and CitSciSort copies it at the next sign-in.

No route of this API lets a person change their own address: every serializer
has `email` read-only, and allauth's own pages are not mounted. The first case
keeps it so. The Django admin is the one place left. Each case about the admin
and the sign-in is tried with the setting on and with it off.
"""
from unittest import mock

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from . import ibercivis_service as service
from .test_ibercivis_account_only import a_person
from .test_ibercivis_account_shown import accept_current_terms
from .test_ibercivis_account_sign_in import SIGN_IN, arrival

User = get_user_model()


class APersonCannotChangeTheirOwnAddress(TestCase):
    """The two routes where a person edits their own details."""

    def test_the_routes_that_edit_a_person_s_details_ignore_the_address(self):
        person = a_person()
        accept_current_terms(person)
        token = Token.objects.create(user=person)

        for route in ('/api/auth/user/', '/api/profiles/update_profile/'):
            with self.subTest(route):
                response = self.client.patch(
                    route, {'email': 'changed@example.invalid', 'first_name': 'Ada'},
                    content_type='application/json', HTTP_AUTHORIZATION=f'Token {token.key}',
                )
                self.assertEqual(response.status_code, 200, response.content)
                person.refresh_from_db()
                self.assertEqual(person.email, 'someone@example.invalid')


@override_settings(**service.SETTINGS)
class TheAdminUserForm(TestCase):

    def setUp(self):
        self.client.force_login(a_person('staff@example.invalid', is_staff=True, is_superuser=True))
        self.person = a_person('someone@example.invalid')

    def change_the_address(self):
        return self.client.post(f'/admin/auth/user/{self.person.pk}/change/', {
            'username': self.person.username,
            'email': 'changed@example.invalid',
            'first_name': '',
            'last_name': '',
            'is_active': 'on',
            'date_joined_0': '2026-01-01',
            'date_joined_1': '00:00:00',
        })

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_shows_the_address_and_does_not_change_it(self):
        page = self.client.get(f'/admin/auth/user/{self.person.pk}/change/')
        self.change_the_address()

        self.assertContains(page, 'someone@example.invalid')
        self.assertNotContains(page, 'name="email"')
        self.person.refresh_from_db()
        self.assertEqual(self.person.email, 'someone@example.invalid')

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_changes_it_again_with_the_setting_off(self):
        response = self.change_the_address()

        self.assertEqual(response.status_code, 302, response.content)
        self.person.refresh_from_db()
        self.assertEqual(self.person.email, 'changed@example.invalid')


@override_settings(**service.SETTINGS)
class TheAdminEmailAddresses(TestCase):
    """allauth's list of addresses, which `admin.py` keeps from changing."""

    def setUp(self):
        self.client.force_login(a_person('staff@example.invalid', is_staff=True, is_superuser=True))
        self.person = a_person('someone@example.invalid', verified=False)
        self.address = EmailAddress.objects.get(user=self.person)

    def change_the_address(self):
        return self.client.post(f'/admin/account/emailaddress/{self.address.pk}/change/', {
            'user': self.person.pk, 'email': 'changed@example.invalid', 'verified': 'on', 'primary': 'on',
        })

    def add_an_address(self):
        return self.client.post('/admin/account/emailaddress/add/', {
            'user': self.person.pk, 'email': 'another@example.invalid', 'verified': 'on',
        })

    def mark_it_confirmed(self):
        return self.client.post('/admin/account/emailaddress/', {
            'action': 'make_verified', '_selected_action': [self.address.pk],
        })

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_shows_the_addresses_and_changes_none_of_them(self):
        page = self.client.get(f'/admin/account/emailaddress/{self.address.pk}/change/')
        self.change_the_address()
        self.add_an_address()
        self.mark_it_confirmed()

        self.assertContains(page, 'someone@example.invalid')
        self.assertNotContains(page, 'name="email"')
        self.assertEqual(
            list(EmailAddress.objects.filter(user=self.person).values_list('email', 'verified')),
            [('someone@example.invalid', False)],
        )

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_staff_can_still_delete_an_account_that_has_an_address(self):
        # The admin deletes an account only if staff may delete each row that
        # goes with it, its addresses included.
        response = self.client.post(f'/admin/auth/user/{self.person.pk}/delete/', {'post': 'yes'})

        self.assertEqual(response.status_code, 302, response.content)
        self.assertFalse(User.objects.filter(pk=self.person.pk).exists())

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_changes_them_again_with_the_setting_off(self):
        self.change_the_address()

        self.address.refresh_from_db()
        self.assertEqual((self.address.email, self.address.verified), ('changed@example.invalid', True))

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_marks_one_confirmed_again_with_the_setting_off(self):
        self.mark_it_confirmed()

        self.address.refresh_from_db()
        self.assertTrue(self.address.verified)


@override_settings(**service.SETTINGS)
class EachSignInCopiesTheAddress(TestCase):
    """A person who already signed in once with their Ibercivis account, and
    who has changed their address there since."""

    def setUp(self):
        with service.signing_in(email='before@example.invalid'):
            self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.person = User.objects.get()

    def sign_in_again(self, email='after@example.invalid'):
        with service.signing_in(email=email):
            response = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.person.refresh_from_db()

    def addresses(self):
        return list(EmailAddress.objects.filter(user=self.person).values_list('email', 'verified', 'primary'))

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_the_new_address_replaces_the_old_one_as_confirmed(self):
        self.sign_in_again()

        self.assertEqual(self.person.email, 'after@example.invalid')
        self.assertEqual(self.addresses(), [('after@example.invalid', True, True)])

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_the_address_stays_as_it_was_with_the_setting_off(self):
        self.sign_in_again()

        self.assertEqual(self.person.email, 'before@example.invalid')
        self.assertEqual(self.addresses(), [('before@example.invalid', True, True)])

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_a_difference_in_letter_case_alone_changes_nothing(self):
        self.sign_in_again('Before@Example.invalid')

        self.assertEqual(self.person.email, 'before@example.invalid')
        self.assertEqual(self.addresses(), [('before@example.invalid', True, True)])

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_the_same_address_gets_its_confirmed_row_back_after_staff_deleted_it(self):
        EmailAddress.objects.filter(user=self.person).delete()

        self.sign_in_again('before@example.invalid')

        self.assertEqual(self.person.email, 'before@example.invalid')
        self.assertEqual(self.addresses(), [('before@example.invalid', True, True)])

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_an_address_another_account_has_changes_nothing_and_is_logged(self):
        other = a_person('After@example.invalid')

        with self.assertLogs('apps.authentication.ibercivis_account', 'WARNING') as logged:
            self.sign_in_again()

        self.assertEqual(self.person.email, 'before@example.invalid')
        self.assertEqual(self.addresses(), [('before@example.invalid', True, True)])
        other.refresh_from_db()
        self.assertEqual(other.email, 'After@example.invalid')
        self.assertIn(f'account {other.pk}', logged.output[0])
        self.assertNotIn('example.invalid', logged.output[0].lower())

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_an_address_another_sign_in_takes_at_the_same_moment_changes_nothing_and_is_logged(self):
        # Another account takes the address after the check and before the
        # write, so the database refuses the write. The rollback also removes
        # the other account's row, so nothing below looks for it.
        other = a_person('other@example.invalid')
        save = User.save

        def another_sign_in_takes_it_first(user, *args, **kwargs):
            if kwargs.get('update_fields') == ['email']:
                EmailAddress.objects.create(user=other, email='after@example.invalid', verified=True)
            return save(user, *args, **kwargs)

        with mock.patch.object(User, 'save', autospec=True, side_effect=another_sign_in_takes_it_first), \
                self.assertLogs('apps.authentication.ibercivis_account', 'WARNING') as logged:
            self.sign_in_again()

        self.assertEqual(self.person.email, 'before@example.invalid')
        self.assertEqual(self.addresses(), [('before@example.invalid', True, True)])
        self.assertIn(f'account {self.person.pk}', logged.output[0])
        self.assertNotIn('example.invalid', logged.output[0].lower())

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_an_address_only_allauth_records_for_another_account_also_changes_nothing(self):
        other = a_person('other@example.invalid')
        EmailAddress.objects.create(user=other, email='after@example.invalid', verified=False)

        with self.assertLogs('apps.authentication.ibercivis_account', 'WARNING'):
            self.sign_in_again()

        self.assertEqual(self.person.email, 'before@example.invalid')
