"""
What `seed_local` refuses to do, which is the only part of it worth a test:
it invents credentials, prints them, and `--reset` deletes.

Run: python manage.py test apps.classifications.tests.test_seed_local --settings=config.settings_test
"""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.classifications.management.commands.seed_local import DOMAIN
from apps.classifications.models import Abstract

User = get_user_model()


def seed(*args):
    call_command('seed_local', *args, stdout=StringIO(), stderr=StringIO())


@override_settings(DEBUG=True)
class RefusingADatabaseItDidNotMake(TestCase):
    """The guard that stands between `--reset` and somebody's real data."""

    def setUp(self):
        # What a previous run leaves behind.
        self.seeded = User.objects.create_user(
            username='ada', email=f'ada@{DOMAIN}', password='x',
        )
        self.abstract = Abstract.objects.create(title='A real abstract', abstract_text='…')
        # An account this command did not make. Signing in with an Ibercivis
        # account locally leaves exactly this behind, which is why the guard
        # firing after the deletion was worth finding.
        self.outsider = User.objects.create_user(
            username='someone', email='someone@ibercivis.es', password='x',
        )

    def test_it_refuses_and_says_how_many(self):
        with self.assertRaises(CommandError) as refused:
            seed('--reset')

        self.assertIn('1 account(s) this command did not create', str(refused.exception))

    def test_reset_deletes_nothing_when_it_is_refused(self):
        with self.assertRaises(CommandError):
            seed('--reset')

        self.assertTrue(User.objects.filter(pk=self.seeded.pk).exists())
        self.assertTrue(Abstract.objects.filter(pk=self.abstract.pk).exists())

    def test_the_outsider_is_left_alone_too(self):
        with self.assertRaises(CommandError):
            seed('--reset')

        self.assertTrue(User.objects.filter(pk=self.outsider.pk).exists())

    def test_without_reset_it_refuses_the_same_way(self):
        with self.assertRaises(CommandError):
            seed()

        self.assertTrue(User.objects.filter(pk=self.seeded.pk).exists())


class RefusingSomethingThatIsNotALocalEnvironment(TestCase):
    @override_settings(DEBUG=False)
    def test_debug_off_is_refused_before_anything_is_read(self):
        with self.assertRaises(CommandError) as refused:
            seed('--reset')

        self.assertIn('DEBUG is off', str(refused.exception))

    @override_settings(DEBUG=False)
    def test_debug_off_deletes_nothing(self):
        kept = User.objects.create_user(
            username='ada', email=f'ada@{DOMAIN}', password='x',
        )

        with self.assertRaises(CommandError):
            seed('--reset')

        self.assertTrue(User.objects.filter(pk=kept.pk).exists())
