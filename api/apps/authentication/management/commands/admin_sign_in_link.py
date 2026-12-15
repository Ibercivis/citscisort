"""
    python manage.py admin_sign_in_link someone@example.org

`apps/authentication/admin_sign_in_link.py` says when it is for and how long the
link lasts.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.authentication.admin_sign_in_link import LIFETIME, link_path, staff_accounts


class Command(BaseCommand):
    help = 'Print a single-use link into the admin for an active staff account.'

    def add_arguments(self, parser):
        parser.add_argument('account', help='The email address of the account, or its username.')

    def handle(self, *args, account, **options):
        if not settings.IBERCIVIS_ACCOUNT_ONLY:
            raise CommandError('IBERCIVIS_ACCOUNT_ONLY is off, so the admin takes a password.')
        matches = list(staff_accounts().filter(Q(email__iexact=account) | Q(username=account))[:2])
        if len(matches) != 1:
            raise CommandError(f'No single active staff account matches {account!r}.')
        minutes = int(LIFETIME.total_seconds() // 60)
        self.stdout.write(f'Works once, for {minutes} minutes:')
        self.stdout.write(f'{settings.API_PUBLIC_URL}{link_path(matches[0])}')
