"""
`manage.py admin_sign_in_link`: a single-use link into the admin, for staff who
cannot sign in through the web app.
"""
from datetime import datetime, timedelta
from io import StringIO
from urllib.parse import urlsplit

from allauth.account.forms import default_token_generator
from django.contrib.auth import SESSION_KEY, get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from freezegun import freeze_time

from . import ibercivis_service as service
from .test_ibercivis_account_only import a_person

User = get_user_model()

@override_settings(IBERCIVIS_ACCOUNT_ONLY=True, API_PUBLIC_URL='http://testserver', **service.SETTINGS)
class AnAdminSignInLinkFromTheServer(TestCase):
    """`manage.py admin_sign_in_link`, for when the Ibercivis sign-in cannot be
    reached. It takes the address a staff member knows rather than the
    username they were never shown."""

    def setUp(self):
        self.staff = a_person('staff@example.invalid', is_staff=True)

    def link(self, who='staff@example.invalid'):
        out = StringIO()
        call_command('admin_sign_in_link', who, stdout=out)
        url = next(line for line in out.getvalue().split() if line.startswith('http'))
        return urlsplit(url).path

    def follow(self, link):
        return self.client.post(link)

    def test_the_link_opens_the_admin_as_that_staff_member(self):
        response = self.follow(self.link())

        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)
        admin = self.client.get('/admin/')
        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.context['user'], self.staff)

    def test_opening_the_link_only_asks(self):
        """Whatever fetches a link to preview it signs nobody in, and does not
        use it up."""
        link = self.link()

        page = self.client.get(link)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, '<form method="post"')
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(self.follow(link).status_code, 302)

    def test_the_generated_username_works_too(self):
        self.assertEqual(self.follow(self.link(self.staff.username)).status_code, 302)

    def test_it_works_once(self):
        link = self.link()
        self.follow(link)
        self.client.logout()

        again = self.follow(link)

        self.assertEqual(again.status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_it_expires_after_ten_minutes(self):
        link = self.link()

        # Naive local time, which is what Django's token generator reads.
        with freeze_time(datetime.now() + timedelta(minutes=11)):
            response = self.follow(link)

        self.assertEqual(response.status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_a_password_reset_token_is_not_a_link(self):
        uid = self.link().split('/')[-3]
        reset_token = default_token_generator.make_token(self.staff)

        response = self.follow(f'/admin/sign-in/{uid}/{reset_token}/')

        self.assertEqual(response.status_code, 403)

    def test_it_is_not_made_for_an_account_that_is_not_staff(self):
        a_person('classifier@example.invalid')

        with self.assertRaises(CommandError):
            self.link('classifier@example.invalid')

    def test_it_is_not_made_when_two_staff_accounts_have_the_address(self):
        User.objects.create_user(
            'staff2_abcd1234', 'Staff@example.invalid', 'their-own-password', is_staff=True,
        )

        with self.assertRaises(CommandError):
            self.link('staff@example.invalid')

    def test_a_link_for_an_account_made_inactive_does_nothing(self):
        link = self.link()
        User.objects.filter(pk=self.staff.pk).update(is_active=False)

        self.assertEqual(self.follow(link).status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_a_link_for_somebody_who_stopped_being_staff_does_nothing(self):
        link = self.link()
        User.objects.filter(pk=self.staff.pk).update(is_staff=False)

        self.assertEqual(self.follow(link).status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_it_is_not_made_while_the_admin_takes_a_password(self):
        with override_settings(IBERCIVIS_ACCOUNT_ONLY=False), self.assertRaises(CommandError):
            self.link()

    def test_a_link_does_nothing_while_the_admin_takes_a_password(self):
        link = self.link()

        with override_settings(IBERCIVIS_ACCOUNT_ONLY=False):
            asked = self.client.get(link)
            followed = self.follow(link)

        self.assertEqual(asked.status_code, 404)
        self.assertEqual(followed.status_code, 404)
        self.assertNotIn(SESSION_KEY, self.client.session)
