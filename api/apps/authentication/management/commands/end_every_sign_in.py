"""
Signs everybody out: deletes every API token and every Django session.

Run once `IBERCIVIS_ACCOUNT_ONLY` is on, and it refuses to run before. With the
other ways in still open, somebody could sign in with a password a moment
after and keep a token this did not see.

What it ends, and what ends the rest:

- **API tokens**, with the ID token kept beside each for signing out.
- **Django sessions**: the admin's, the RQ dashboard's, and the one any sign-in
  through allauth leaves behind.
- **Password reset links and confirmation links** are not stored, so there is
  nothing to delete. `IBERCIVIS_ACCOUNT_ONLY` refuses the routes that accept
  them, and they expire on their own after `PASSWORD_RESET_TIMEOUT` and
  `ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS`. Turning the setting off before then
  brings them back.

No password, account or Google connection is changed. Whoever signs in with an
Ibercivis account afterwards gets a new token as usual.
"""
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.authtoken.models import Token


class Command(BaseCommand):
    help = 'Delete every API token and every session. Requires IBERCIVIS_ACCOUNT_ONLY.'

    def handle(self, *args, **options):
        if not settings.IBERCIVIS_ACCOUNT_ONLY:
            raise CommandError(
                'IBERCIVIS_ACCOUNT_ONLY is off. Turn it on first, or a password '
                'sign-in right after this would keep its token.'
            )
        with transaction.atomic():
            _, tokens = Token.objects.all().delete()
            _, sessions = Session.objects.all().delete()
        self.stdout.write(
            f"Deleted {tokens.get('authtoken.Token', 0)} API tokens "
            f"and {sessions.get('sessions.Session', 0)} sessions."
        )
