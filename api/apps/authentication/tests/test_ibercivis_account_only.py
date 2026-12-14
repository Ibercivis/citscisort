"""
`IBERCIVIS_ACCOUNT_ONLY`: every way into CitSciSort but an Ibercivis account,
closed by one setting and reopened by the same one.

What it closes is in `apps/authentication/ibercivis_account_only.py`. Each way
in below is tried once with the setting on and once with it off, so that
reopening is shown as plainly as closing.
"""
from datetime import datetime, timedelta
from io import StringIO
from urllib.parse import urlsplit

from allauth.account.forms import default_token_generator
from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.account.utils import user_pk_to_url_str
from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import URLResolver, get_resolver
from freezegun import freeze_time
from rest_framework.authtoken.models import Token
from rest_framework.permissions import IsAdminUser, IsAuthenticated

from apps.authentication.ibercivis_account_only import CLOSED

from . import ibercivis_service as service
from .test_ibercivis_account_settings import google_id_token
from .test_ibercivis_account_sign_in import SIGN_IN, arrival

User = get_user_model()

PASSWORD = 'their-own-password'
NEW_PASSWORD = 'a-new-and-long-enough-password'


def a_person(email='someone@example.invalid', *, verified=True, **extra):
    person = User.objects.create_user(
        username=f'{email.split("@")[0]}_abcd1234', email=email, password=PASSWORD, **extra,
    )
    EmailAddress.objects.create(user=person, email=email, verified=verified, primary=True)
    return person


class AWayIn:
    """One way in. A subclass says how to try it, and what trying it does when
    it is open; the two cases are the same for every way in."""

    def attempt(self):
        raise NotImplementedError

    def assert_it_worked(self, response):
        raise NotImplementedError

    def assert_nothing_happened(self):
        raise NotImplementedError

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_is_refused_with_the_setting_on(self):
        response = self.attempt()

        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.json()['code'], 'ibercivis_account_only')
        self.assertIn('Ibercivis', response.json()['detail'])
        self.assert_nothing_happened()

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_works_again_with_the_setting_off(self):
        self.assert_it_worked(self.attempt())


@override_settings(**service.SETTINGS)
class SigningInWithAPassword(AWayIn, TestCase):

    def setUp(self):
        self.person = a_person()

    def attempt(self):
        return self.client.post(
            '/api/auth/login/',
            {'email': 'someone@example.invalid', 'password': PASSWORD},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Token.objects.get(key=response.json()['key']).user, self.person)

    def assert_nothing_happened(self):
        self.assertFalse(Token.objects.exists())


@override_settings(**service.SETTINGS)
class Registering(AWayIn, TestCase):

    def attempt(self):
        return self.client.post(
            '/api/auth/registration/',
            {'email': 'newcomer@example.invalid', 'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(User.objects.filter(email='newcomer@example.invalid').exists())

    def assert_nothing_happened(self):
        self.assertFalse(User.objects.exists())
        self.assertEqual(mail.outbox, [])


@override_settings(**service.SETTINGS)
class ConfirmingAnAddress(AWayIn, TestCase):
    """Not a sign-in, but it decides whether an account can be linked, and it
    is the last step of registering."""

    def setUp(self):
        self.person = a_person(verified=False)
        self.address = EmailAddress.objects.get(user=self.person)

    def attempt(self):
        return self.client.post(
            '/api/auth/registration/verify-email/',
            {'key': EmailConfirmationHMAC(self.address).key},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.address.refresh_from_db()
        self.assertTrue(self.address.verified)

    def assert_nothing_happened(self):
        self.address.refresh_from_db()
        self.assertFalse(self.address.verified)


@override_settings(**service.SETTINGS)
class AskingForTheConfirmationMailAgain(AWayIn, TestCase):

    def setUp(self):
        a_person(verified=False)

    def attempt(self):
        return self.client.post(
            '/api/auth/registration/resend-email/',
            {'email': 'someone@example.invalid'},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(mail.outbox), 1)

    def assert_nothing_happened(self):
        self.assertEqual(mail.outbox, [])


@override_settings(**service.SETTINGS)
class AskingForAPasswordReset(AWayIn, TestCase):

    def setUp(self):
        a_person()

    def attempt(self):
        return self.client.post(
            '/api/auth/password/reset/',
            {'email': 'someone@example.invalid'},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(mail.outbox), 1)

    def assert_nothing_happened(self):
        self.assertEqual(mail.outbox, [])


@override_settings(**service.SETTINGS)
class FollowingAPasswordResetLink(AWayIn, TestCase):
    """A link mailed before the setting went on is refused, and the password
    it would have replaced is still the one stored."""

    def setUp(self):
        self.person = a_person()
        self.uid = user_pk_to_url_str(self.person)
        self.token = default_token_generator.make_token(self.person)

    def attempt(self):
        return self.client.post(
            '/api/auth/password/reset/confirm/',
            {'uid': self.uid, 'token': self.token,
             'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.person.refresh_from_db()
        self.assertTrue(self.person.check_password(NEW_PASSWORD))

    def assert_nothing_happened(self):
        self.person.refresh_from_db()
        self.assertTrue(self.person.check_password(PASSWORD))


@override_settings(**service.SETTINGS)
class SigningInWithGoogle(AWayIn, TestCase):

    def setUp(self):
        self.person = a_person()

    def attempt(self):
        token = google_id_token(email='someone@example.invalid')
        return self.client.post(
            '/api/auth/google/',
            {'access_token': token, 'id_token': token},
            content_type='application/json',
        )

    def assert_it_worked(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Token.objects.get(key=response.json()['key']).user, self.person)

    def assert_nothing_happened(self):
        self.assertFalse(Token.objects.exists())
        self.assertNotIn(SESSION_KEY, self.client.session)


@override_settings(**service.SETTINGS)
class StaffAtTheAdmin(TestCase):
    """The admin takes a username, and CitSciSort generates usernames that
    nobody is shown."""

    def setUp(self):
        self.staff = a_person('staff@example.invalid', is_staff=True)

    def password_form(self):
        return self.client.post(
            '/admin/login/?next=/admin/',
            {'username': self.staff.username, 'password': PASSWORD, 'next': '/admin/'},
        )

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_the_password_form_is_refused_and_points_at_the_web_sign_in(self):
        page = self.client.get('/admin/login/?next=/admin/')
        response = self.password_form()

        self.assertEqual(page.status_code, 403)
        self.assertContains(page, 'http://localhost:3000/login', status_code=403)
        self.assertNotContains(page, 'type="password"', status_code=403)
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_the_password_form_works_again_with_the_setting_off(self):
        response = self.password_form()

        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_a_staff_member_linked_on_arrival_reaches_the_admin(self):
        with service.signing_in(email='staff@example.invalid'):
            offer = self.client.post(
                SIGN_IN, arrival(),
                content_type='application/json',
            )
        self.assertEqual(offer.status_code, 202, offer.content)
        with service.signing_in(email='staff@example.invalid'):
            linked = self.client.post(
                '/api/auth/ibercivis/link/',
                {'link_ticket': offer.json()['link_ticket'], 'accept': True},
                content_type='application/json',
            )
        self.assertEqual(linked.status_code, 200, linked.content)

        admin = self.client.get('/admin/')

        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.context['user'], self.staff)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_somebody_who_is_not_staff_does_not(self):
        a_person('classifier@example.invalid')
        with service.signing_in(
            email='classifier@example.invalid', subject='9f1b0c7e-0000-4000-8000-000000000009',
        ):
            offer = self.client.post(
                SIGN_IN, arrival(),
                content_type='application/json',
            )
            self.client.post(
                '/api/auth/ibercivis/link/',
                {'link_ticket': offer.json()['link_ticket'], 'accept': True},
                content_type='application/json',
            )

        self.assertEqual(self.client.get('/admin/').status_code, 302)


#: Routes a person can reach without an account that stay open with the
#: setting on, each with the reason it is not a way in.
OPEN_WITHOUT_AN_ACCOUNT = {
    'ibercivis-login': 'the way in that remains',
    'ibercivis-link': 'the step that links an existing account to it',
    'admin-sign-in-link': 'takes only a link printed by a shell on the server',
    'rest_logout': 'ends a sign-in',
    'api/auth/logout/': 'ends a sign-in; the same view, ahead of the one above',
    'csrf-token': 'sets a cookie',
    'sign-in-options': 'says whether this setting is on',
    'schema': 'the API description',
    'swagger-ui': 'the API description',
    'redoc': 'the API description',
    'general-stats': 'anonymous reading',
    'abstract-stats': 'anonymous reading',
    'well-known-stats': 'anonymous reading',
    'engagement-unsubscribe': 'stops engagement mail; signs nobody in',
    'account_confirm_email': 'declared so a confirmation mail can name a URL; renders nothing',
    'account_email_verification_sent': 'declared for the same reason; renders nothing',
}

#: Views that need an account without saying so in DRF's terms.
NEEDS_STAFF = ('admin:', 'rq_')


def every_route(resolver=None, prefix='', namespace=''):
    for pattern in (resolver or get_resolver()).url_patterns:
        if isinstance(pattern, URLResolver):
            inner = namespace + (f'{pattern.namespace}:' if pattern.namespace else '')
            yield from every_route(pattern, prefix + str(pattern.pattern), inner)
        else:
            route = prefix + str(pattern.pattern)
            name = namespace + (pattern.name or route)
            yield name, getattr(pattern.callback, 'cls', None)


def needs_an_account(name, view):
    if name.startswith(NEEDS_STAFF):
        return name != 'admin:login'
    return view is not None and any(
        issubclass(permission, (IsAuthenticated, IsAdminUser))
        for permission in view.permission_classes
    )


class TheInventory(TestCase):
    """Every route reachable without an account is either closed by the
    setting or listed above as no way in. A route added later that is neither
    fails here until somebody decides which it is."""

    def test_every_route_without_an_account_is_closed_or_named(self):
        undecided = sorted(
            name for name, view in every_route()
            if not needs_an_account(name, view)
            and name not in CLOSED and name not in OPEN_WITHOUT_AN_ACCOUNT
        )

        self.assertEqual(undecided, [])

    def test_everything_named_still_exists(self):
        """So that a route renamed by a library upgrade is noticed, rather
        than its old name sitting in the list protecting nothing."""

        names = {name for name, _view in every_route()}

        self.assertEqual(sorted(CLOSED - names), [])
        self.assertEqual(sorted(set(OPEN_WITHOUT_AN_ACCOUNT) - names), [])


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


@override_settings(IBERCIVIS_ACCOUNT_LINKING=False, **service.SETTINGS)
class ArrivingWithTheSettingOn(TestCase):
    """The setting turns linking on by itself."""

    def setUp(self):
        self.person = a_person('arrival@example.invalid')

    def arrive(self):
        with service.signing_in(email='arrival@example.invalid'):
            return self.client.post(
                SIGN_IN, arrival(),
                content_type='application/json',
            )

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_a_confirmed_address_reaches_its_account_through_the_link_step(self):
        offer = self.arrive()
        self.assertEqual(offer.status_code, 202, offer.content)

        accepted = self.client.post(
            '/api/auth/ibercivis/link/',
            {'link_ticket': offer.json()['link_ticket'], 'accept': True},
            content_type='application/json',
        )

        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertEqual(Token.objects.get(key=accepted.json()['key']).user, self.person)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_with_it_off_linking_follows_its_own_setting(self):
        response = self.arrive()

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('Sign in with your password', response.json()['non_field_errors'][0])


class TheWebAppAsksWhichFormsToShow(TestCase):
    """`GET /api/auth/sign-in-options/`, read by the web app before it shows a
    password form, the reset pages or the Google button."""

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True, **service.SETTINGS)
    def test_it_says_so_when_only_an_ibercivis_account_signs_in(self):
        response = self.client.get('/api/auth/sign-in-options/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'ibercivis_account_only': True})

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_and_when_not(self):
        response = self.client.get('/api/auth/sign-in-options/')

        self.assertEqual(response.json(), {'ibercivis_account_only': False})
