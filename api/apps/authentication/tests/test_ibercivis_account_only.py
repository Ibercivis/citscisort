"""
`IBERCIVIS_ACCOUNT_ONLY`: every way into CitSciSort but an Ibercivis account,
closed by one setting and reopened by the same one.

What it closes is in `apps/authentication/ibercivis_account_only.py`. Each way
in below is tried once with the setting on and once with it off, so that
reopening is shown as plainly as closing.
"""
from allauth.account.forms import default_token_generator
from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.account.utils import user_pk_to_url_str
from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import URLResolver, get_resolver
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

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True, FRONTEND_URL='https://app.example.org')
    def test_the_password_form_is_refused_and_points_at_the_web_sign_in(self):
        page = self.client.get('/admin/login/?next=/admin/')
        response = self.password_form()

        self.assertEqual(page.status_code, 403)
        self.assertContains(page, 'https://app.example.org/login', status_code=403)
        self.assertNotContains(page, 'type="password"', status_code=403)
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(SESSION_KEY, self.client.session)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_the_password_form_works_again_with_the_setting_off(self):
        response = self.password_form()

        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    def linked_on_arrival(self, email, **token):
        with service.signing_in(email=email, **token):
            offer = self.client.post(SIGN_IN, arrival(), content_type='application/json')
        self.assertEqual(offer.status_code, 202, offer.content)
        linked = self.client.post(
            '/api/auth/ibercivis/link/',
            {'link_ticket': offer.json()['link_ticket'], 'accept': True},
            content_type='application/json',
        )
        self.assertEqual(linked.status_code, 200, linked.content)
        self.assertIn(SESSION_KEY, self.client.session)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_a_staff_member_linked_on_arrival_reaches_the_admin(self):
        self.linked_on_arrival('staff@example.invalid')

        admin = self.client.get('/admin/')

        self.assertEqual(admin.status_code, 200)
        self.assertEqual(admin.context['user'], self.staff)

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_somebody_who_is_not_staff_does_not(self):
        a_person('classifier@example.invalid')
        self.linked_on_arrival(
            'classifier@example.invalid', subject='9f1b0c7e-0000-4000-8000-000000000009',
        )

        self.assertEqual(self.client.get('/admin/').status_code, 302)
        self.assertContains(
            self.client.get('/admin/login/'), 'no access to the admin', status_code=403,
        )


@override_settings(**service.SETTINGS)
class SettingAPasswordInTheAdmin(TestCase):
    """The admin's form that sets another account's password. It does not ask
    for the old password. So an account without a password, such as one that an
    Ibercivis sign-in created, could get a password that signs in as soon as
    the setting is off."""

    def setUp(self):
        self.client.force_login(a_person('staff@example.invalid', is_staff=True, is_superuser=True))
        self.person = User.objects.create_user('newcomer_abcd1234', 'newcomer@example.invalid')

    def set_a_password(self):
        return self.client.post(f'/admin/auth/user/{self.person.pk}/password/', {
            'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD,
        })

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_with_the_setting_on_staff_set_no_password(self):
        self.assertEqual(self.set_a_password().status_code, 403)

        self.person.refresh_from_db()
        self.assertFalse(self.person.has_usable_password())

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_with_the_setting_off_staff_set_one_as_before(self):
        self.assertEqual(self.set_a_password().status_code, 302)

        self.person.refresh_from_db()
        self.assertTrue(self.person.check_password(NEW_PASSWORD))

    def the_change_page(self):
        return self.client.get(f'/admin/auth/user/{self.person.pk}/change/')

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_with_the_setting_on_the_account_page_does_not_link_to_the_form(self):
        self.assertNotContains(self.the_change_page(), f'{self.person.pk}/password/')

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_with_the_setting_off_the_account_page_links_to_it_as_before(self):
        self.assertContains(self.the_change_page(), f'{self.person.pk}/password/')


@override_settings(**service.SETTINGS)
class AddingAnAccountInTheAdmin(TestCase):
    """The admin's form that creates an account sets its password too."""

    def setUp(self):
        self.client.force_login(a_person('staff@example.invalid', is_staff=True, is_superuser=True))

    def add_an_account(self):
        return self.client.post('/admin/auth/user/add/', {
            'username': 'newcomer', 'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD,
        })

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True)
    def test_with_the_setting_on_staff_add_no_account(self):
        self.assertEqual(self.add_an_account().status_code, 403)

        self.assertFalse(User.objects.filter(username='newcomer').exists())

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_with_the_setting_off_staff_add_one_as_before(self):
        self.assertEqual(self.add_an_account().status_code, 302)

        self.assertTrue(User.objects.get(username='newcomer').check_password(NEW_PASSWORD))


#: Routes a person can reach without an account that stay open with the
#: setting on, each with the reason it is not a way in.
OPEN_WITHOUT_AN_ACCOUNT = {
    'ibercivis-login': 'the way in that remains',
    'ibercivis-link': 'the step that links an existing account to it',
    'admin-sign-in-link': 'takes only a link printed by a shell on the server',
    'rest_logout': 'ends a sign-in',
    'api/auth/logout/': 'ends a sign-in; the same view, ahead of the one above',
    'admin-logout': 'ends a sign-in',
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
            yield name, permissions_of(pattern.callback)


def permissions_of(callback):
    """What DRF checks on this route: an `@action`'s own permissions, which the
    router passes in `initkwargs`, ahead of its view's."""
    view = getattr(callback, 'cls', None)
    if view is None:
        return None
    return callback.initkwargs.get('permission_classes', view.permission_classes)


def needs_an_account(name, permissions):
    if name.startswith(NEEDS_STAFF):
        return name != 'admin:login'
    return permissions is not None and any(
        issubclass(permission, (IsAuthenticated, IsAdminUser))
        for permission in permissions
    )


class TheInventory(TestCase):
    """Every route reachable without an account is either closed by the
    setting or listed above as no way in. A route added later that is neither
    fails here until somebody decides which it is.

    A view that picks its permissions in `get_permissions()` is judged by its
    `permission_classes`."""

    def test_every_route_without_an_account_is_closed_or_named(self):
        undecided = sorted(
            name for name, permissions in every_route()
            if not needs_an_account(name, permissions)
            and name not in CLOSED and name not in OPEN_WITHOUT_AN_ACCOUNT
        )

        self.assertEqual(undecided, [])

    def test_everything_named_still_exists(self):
        """So that a route renamed by a library upgrade is noticed, rather
        than its old name sitting in the list protecting nothing."""

        names = {name for name, _permissions in every_route()}

        self.assertEqual(sorted(CLOSED - names), [])
        self.assertEqual(sorted(set(OPEN_WITHOUT_AN_ACCOUNT) - names), [])


class TheWebAppAsksWhichFormsToShow(TestCase):
    """`GET /api/auth/sign-in-options/`, read by the web app before it shows a
    password form, the reset pages or the Google button."""

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True, **service.SETTINGS)
    def test_it_says_so_when_only_an_ibercivis_account_signs_in(self):
        response = self.client.get('/api/auth/sign-in-options/')

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ibercivis_account_only'])

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=True, **service.SETTINGS)
    def test_it_names_the_page_where_a_person_changes_their_address(self):
        response = self.client.get('/api/auth/sign-in-options/')

        self.assertEqual(
            response.json()['account_console_url'],
            'http://ibercivis-account.invalid/realms/citsci/account',
        )

    @override_settings(IBERCIVIS_ACCOUNT_ONLY=False)
    def test_and_when_not(self):
        response = self.client.get('/api/auth/sign-in-options/')

        self.assertEqual(response.json(), {'ibercivis_account_only': False})
