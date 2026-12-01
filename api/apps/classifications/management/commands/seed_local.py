"""
Fill a local database with enough to click through CitSciSort.

    python manage.py seed_local
    python manage.py seed_local --reset    # undo exactly what this made, then redo it

Two halves. The abstracts are real, read from `local_dev/abstracts.json`;
everything about a human being — the accounts, their profiles, their work,
their debate and the author line on each paper — is invented here. Nothing is
copied from the server.

`LOCAL-DEV.md` at the root of this repository says what that buys and what each
seeded account is for. This file is the mechanism.
"""
import json
import pathlib
from datetime import timedelta

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.abstracts.models import Abstract
from apps.classifications.models import (
    AbstractDebate,
    Classification,
    DailyActivity,
    DebateComment,
    GoldStandard,
    UserProfile,
)

User = get_user_model()

SNAPSHOT = pathlib.Path(settings.BASE_DIR) / 'local_dev' / 'abstracts.json'

#: Every invented account lives here. `.invalid` is reserved and resolves
#: nowhere (RFC 2606).
DOMAIN = 'example.invalid'

#: What each seeded account is for. One password for all of them on purpose:
#: this database is meant to be thrown away.
PASSWORD = 'local-development-password'
ACCOUNTS = [
    {
        'email': f'ada@{DOMAIN}',
        'first_name': 'Ada',
        'last_name': 'Classifier',
        'institution': 'Universidad de Zaragoza',
        'gold': True,
        'public': True,
        'accepted_legal': True,
        'classifications': 12,
        'purpose': 'the ordinary case: a gold classifier with work behind them',
    },
    {
        'email': f'bruno@{DOMAIN}',
        'first_name': 'Bruno',
        'last_name': 'Reader',
        'institution': 'Ibercivis',
        'gold': False,
        'public': False,
        'accepted_legal': True,
        'classifications': 4,
        'purpose': 'a private profile: appears as Anonymous on every public screen',
    },
    {
        'email': f'carmen@{DOMAIN}',
        'first_name': '',
        'last_name': '',
        'institution': '',
        'gold': False,
        'public': False,
        'accepted_legal': True,
        'classifications': 0,
        'purpose': 'an account that has never classified anything: the empty screens',
    },
    {
        'email': f'dora@{DOMAIN}',
        'first_name': 'Dora',
        'last_name': 'Newcomer',
        'institution': '',
        'gold': False,
        'public': False,
        'accepted_legal': False,
        'classifications': 0,
        'purpose': 'has not accepted the current Terms: 403 everywhere but the legal step',
    },
    {
        'email': f'elena@{DOMAIN}',
        'first_name': 'Elena',
        'last_name': 'Staff',
        'institution': 'Ibercivis',
        'gold': True,
        'public': True,
        'accepted_legal': True,
        'staff': True,
        'classifications': 6,
        'purpose': 'staff: the admin site and the staff activity screens',
    },
]

#: Invented, and obviously so. `local_dev/fetch_abstracts.py` refuses to
#: download the real ones.
AUTHOR_LINES = [
    'Author A; Author B',
    'Author C; Author D; Author E',
    'Author F',
    'Author G; Author H',
]
AFFILIATION_LINE = 'An institution, A city, A country'

#: The codes `populate_categories` creates. Spread over the abstracts so each
#: shape a screen renders has something behind it.
MAIN_CODES = ['main_scientific_results', 'main_meta_research', 'main_not_sure']
META_ASPECTS = [
    ['meta_participation', 'meta_data_quality'],
    ['meta_methodology'],
    ['meta_impact', 'meta_technology', 'meta_ethics'],
]

#: `populate_*` commands this one runs first, so the reference data is whatever
#: this project itself says it is rather than a second copy kept here.
REFERENCE_DATA = [
    'populate_categories',
    'populate_meta_aspect_suggestions',
    'populate_keywords',
    'populate_wos_categories',
    'populate_infrastructures',
    # Last: it ranks keywords, journals and WoS categories by how many
    # abstracts they have, so it needs both of those already in place.
    'populate_challenges',
]

PUBLICATION_TYPES = [Abstract.JOURNAL, Abstract.CONFERENCE, Abstract.BOOK]

#: How many days back an account that classified looks active, so the streak
#: on the dashboard is not always zero.
ACTIVE_DAYS = 4


class Command(BaseCommand):
    help = 'Fill a local database with real abstracts and invented accounts'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete what a previous run of this command made, then make it again',
        )

    def handle(self, *args, **options):
        self.guard()

        # Before `--reset` deletes anything. This check used to run after
        # `undo()`, which made the refusal worthless on the one database it
        # was written for: `DEBUG` is on, so `guard()` passes, and a single
        # account this command did not create -- which clicking a sign-in with
        # an Ibercivis account through locally leaves behind -- cost every
        # seeded account and every abstract before the error was raised.
        existing = User.objects.exclude(email__endswith=f'@{DOMAIN}')
        if existing.exists():
            raise CommandError(
                f'This database holds {existing.count()} account(s) this command did not '
                f'create. It refuses to touch a database that is not a local one. Use a '
                f'fresh database, or delete those accounts first.'
            )

        # `--reset` is inside the transaction, so a rebuild that fails part of
        # the way through puts back what it deleted instead of leaving an
        # empty database and a traceback.
        with transaction.atomic():
            if options['reset']:
                self.undo()

            for command in REFERENCE_DATA:
                self.stdout.write(f'  {command}')
                call_command(command, verbosity=0)

            abstracts = self.make_abstracts()
            accounts = self.make_accounts()
            self.make_classifications(accounts, abstracts)
            self.make_debate(accounts, abstracts)

        self.report(accounts, abstracts)

    # -- guards ------------------------------------------------------------

    def guard(self):
        """Two refusals, because this command invents credentials and prints them."""
        if not settings.DEBUG:
            raise CommandError(
                'DEBUG is off, so this is not a local environment. This command '
                'creates accounts with a published password and refuses to run here.'
            )
        if not SNAPSHOT.exists():
            raise CommandError(
                f'{SNAPSHOT} is missing. It is committed; run '
                f'`python local_dev/fetch_abstracts.py` to rebuild it.'
            )

    def undo(self):
        """Exactly what a previous run made, and nothing else.

        Deleting the accounts takes their profiles, classifications, debates,
        comments, tokens and activity rows with them by cascade. The abstracts
        are deleted separately because nothing of this project's points at
        them from outside, and the reference data is rebuilt by the
        `populate_*` commands rather than deleted here.
        """
        made = User.objects.filter(email__endswith=f'@{DOMAIN}')
        self.stdout.write(f'  --reset: {made.count()} account(s) and every abstract')
        made.delete()
        Abstract.objects.all().delete()

    # -- the real half -----------------------------------------------------

    def make_abstracts(self):
        snapshot = json.loads(SNAPSHOT.read_text())
        abstracts = []
        for index, record in enumerate(snapshot['records']):
            abstracts.append(Abstract(
                title=record['title'],
                abstract_text=record['abstract_text'],
                doi=record['doi'],
                publication_year=record['publication_year'],
                journal=record['journal'],
                research_areas=record['research_areas'],
                times_cited=record['times_cited'],
                url=f"https://doi.org/{record['doi']}" if record['doi'] else '',
                publication_type=PUBLICATION_TYPES[index % len(PUBLICATION_TYPES)],
                # Invented, see AUTHOR_LINES.
                authors=AUTHOR_LINES[index % len(AUTHOR_LINES)],
                affiliations=AFFILIATION_LINE,
                # One in ten is a gold standard, so the gold screens are not
                # empty; one in twelve is inactive, so a filtered-out shape
                # exists.
                is_gold_standard=index % 10 == 0,
                is_active=index % 12 != 11,
            ))
        return Abstract.objects.bulk_create(abstracts)

    # -- the invented half -------------------------------------------------

    def make_accounts(self):
        now = timezone.now()
        accounts = []
        for spec in ACCOUNTS:
            user = User.objects.create_user(
                username=spec['email'].split('@')[0],
                email=spec['email'],
                password=PASSWORD,
                is_staff=spec.get('staff', False),
                is_superuser=spec.get('staff', False),
            )
            # Verified, so the account can sign in: this project requires a
            # confirmed address and no mail can be read in a container.
            EmailAddress.objects.create(
                user=user, email=user.email, verified=True, primary=True,
            )
            # `user.classification_profile` and not a fresh query: a
            # `post_save` on Classification re-saves whatever profile object
            # is cached on the user, so a second copy loaded here would be
            # written back over these fields the moment the first
            # classification is made.
            profile = getattr(user, 'classification_profile', None) \
                or UserProfile.objects.create(user=user)
            profile.first_name = spec['first_name']
            profile.last_name = spec['last_name']
            profile.institution = spec['institution']
            profile.is_gold_user = spec['gold']
            profile.is_profile_public = spec['public']
            profile.newsletter_opt_in = spec['gold']
            profile.newsletter_opt_in_at = now if spec['gold'] else None
            if spec['accepted_legal']:
                profile.terms_version_accepted = settings.CURRENT_TERMS_VERSION
                profile.terms_accepted_at = now
                profile.privacy_version_accepted = settings.CURRENT_PRIVACY_VERSION
                profile.privacy_accepted_at = now
            profile.save()
            Token.objects.get_or_create(user=user)
            accounts.append((spec, user))
        return accounts

    def make_classifications(self, accounts, abstracts):
        now = timezone.now()
        made = 0
        for spec, user in accounts:
            for offset in range(spec['classifications']):
                abstract = abstracts[(made + offset) % len(abstracts)]
                main = MAIN_CODES[offset % len(MAIN_CODES)]
                Classification.objects.create(
                    user=user,
                    abstract=abstract,
                    main_classification=main,
                    meta_aspects=(
                        META_ASPECTS[offset % len(META_ASPECTS)]
                        if main == 'main_meta_research' else []
                    ),
                    comments='A note somebody left while classifying.' if offset == 0 else '',
                    time_spent_seconds=40 + offset * 7,
                )
            made += spec['classifications']

            # The daily-count and day-streak screens read these rows, and
            # nothing else here produces them: `created_at` on a
            # Classification is `auto_now_add`, so every seeded one is today
            # and no streak would show. Only for somebody who classified.
            if spec['classifications']:
                for day in range(ACTIVE_DAYS):
                    DailyActivity.objects.get_or_create(
                        user=user, date=(now - timedelta(days=day)).date(),
                    )

        # A classification nobody is attached to any more: the shape left
        # behind when somebody deletes their account and asks for the work to
        # be kept. Nothing else in this project produces it, and the activity
        # feed and the stats both have to render it.
        #
        # Made the way deleting an account makes it — `.update()` on a row
        # that had a user — and not with `user=None` passed to `create()`.
        # That second way raises: `update_classification_counts` in
        # `signals.py` reads `instance.user.classification_profile` on every
        # newly created row, and the column is nullable. Account deletion
        # avoids it because `.update()` sends no `post_save`.
        orphaned = Classification.objects.create(
            user=accounts[0][1],
            abstract=abstracts[-1],
            main_classification='main_scientific_results',
            comments='',
            time_spent_seconds=55,
        )
        Classification.objects.filter(pk=orphaned.pk).update(user=None)

        # One abstract that has reached consensus, so the finished shape
        # exists beside the unfinished ones.
        for abstract in abstracts:
            abstract.current_classifications_count = abstract.classifications.count()
        Abstract.objects.bulk_update(abstracts, ['current_classifications_count'])

        settled = abstracts[0]
        settled.consensus_reached = True
        settled.required_classifications = 1
        settled.save(update_fields=['consensus_reached', 'required_classifications'])
        GoldStandard.objects.get_or_create(
            abstract=settled,
            defaults={
                'main_classification': 'main_scientific_results',
                'main_agreement_score': 0.85,
                'num_gold_classifications': 2,
            },
        )

    def make_debate(self, accounts, abstracts):
        (_, ada), (_, bruno) = accounts[0], accounts[1]
        debate = AbstractDebate.objects.create(
            abstract=abstracts[1],
            initiator=ada,
            text='Is this meta-research or a scientific result? The methods section reads both ways.',
        )
        DebateComment.objects.create(
            debate=debate,
            user=bruno,
            text='Meta-research, I think: the subject is the data-quality method rather than a finding.',
        )
        DebateComment.objects.create(
            debate=debate,
            user=ada,
            text='Agreed. Reclassifying.',
        )
        # A closed one too, because the screens render it differently.
        closed = AbstractDebate.objects.create(
            abstract=abstracts[2],
            initiator=bruno,
            text='Settled: this one is a scientific result.',
            is_closed=True,
        )
        DebateComment.objects.create(debate=closed, user=ada, text='Yes.')

    # -- what it made ------------------------------------------------------

    def report(self, accounts, abstracts):
        self.stdout.write(self.style.SUCCESS(
            f'\nSeeded {len(abstracts)} abstracts and {len(accounts)} accounts.'
        ))
        self.stdout.write(f'Every account signs in with the password: {PASSWORD}\n')
        for spec, user in accounts:
            token = Token.objects.get(user=user).key
            self.stdout.write(f'  {user.email:<28} {spec["purpose"]}')
            self.stdout.write(f'  {"":<28} token {token}')
        self.stdout.write(
            '\nThe abstracts are real (OpenAlex, CC0). Every account, profile, '
            'classification, debate and author line is invented.'
        )
