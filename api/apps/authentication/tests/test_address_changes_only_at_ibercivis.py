"""
With `IBERCIVIS_ACCOUNT_ONLY` on, a person changes their email address only in
their Ibercivis account, and CitSciSort copies it at the next sign-in.

No route of this API lets a person change their own address: every serializer
has `email` read-only, and allauth's own pages are not mounted. The Django
admin is the one place left, so these cases are about the admin. Each one is
tried with the setting on and with it off.
"""
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import ibercivis_service as service
from .test_ibercivis_account_only import a_person

User = get_user_model()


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
    """allauth's list of addresses, which `admin.py` makes view-only."""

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

    def delete_it(self):
        return self.client.post(f'/admin/account/emailaddress/{self.address.pk}/delete/', {'post': 'yes'})

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_shows_the_addresses_and_changes_none_of_them(self):
        page = self.client.get(f'/admin/account/emailaddress/{self.address.pk}/change/')
        self.change_the_address()
        self.add_an_address()
        self.mark_it_confirmed()
        self.delete_it()

        self.assertContains(page, 'someone@example.invalid')
        self.assertNotContains(page, 'name="email"')
        self.assertEqual(
            list(EmailAddress.objects.filter(user=self.person).values_list('email', 'verified')),
            [('someone@example.invalid', False)],
        )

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
