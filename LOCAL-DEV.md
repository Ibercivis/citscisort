# Running CitSciSort on a laptop

Everything here is additive and lives on the `federation` branch. Nothing in it
deploys, and nothing in it changes how the server runs.

**No production data.** The abstracts are real, taken from a public source; every
account, profile, classification, debate and author line is invented. Nothing is
copied from the server, so there is nothing to anonymise.

## Start it

```sh
docker compose -f docker-compose.local.yml up -d --build
docker compose -f docker-compose.local.yml exec api python manage.py migrate
docker compose -f docker-compose.local.yml exec api python manage.py seed_local
```

Then the front end, on the host:

```sh
cd react-code && npm ci && npm run dev -- --port 3020
```

| | |
|---|---|
| App | <http://localhost:3020/> |
| API | <http://localhost:8030/> |
| API docs | <http://localhost:8030/api/docs/> |
| Django admin | <http://localhost:8030/admin/> |
| Inbox (every message this stack sends) | <http://localhost:8028/> |

The ports are deliberately unusual. A laptop running the other Ibercivis stacks
already has something on 8000, 8010, 8020, 3000 and 3001.

`npm ci`, not `npm install`: the committed lockfile is the tree that is known to
build.

## What it seeds

```sh
docker compose -f docker-compose.local.yml exec api python manage.py seed_local
docker compose -f docker-compose.local.yml exec api python manage.py seed_local --reset
```

`--reset` deletes exactly what a previous run made — the accounts it created and
every abstract — and makes it again. It refuses to run with `DEBUG` off, and it
refuses a database holding any account it did not create itself, so it cannot be
pointed at something real by accident.

Five accounts, all on `example.invalid`, which can never resolve (RFC 2606), so
nothing typed into a local form reaches anybody. They all share one password,
printed by the command along with each one's API token:

| Account | What it is for |
|---|---|
| `ada@example.invalid` | A gold classifier with work behind them: the ordinary case |
| `bruno@example.invalid` | A private profile: appears as `Anonymous` on every public screen |
| `carmen@example.invalid` | Has never classified anything: the empty screens |
| `dora@example.invalid` | Has **not** accepted the current Terms: 403 everywhere but the legal step |
| `elena@example.invalid` | Staff: the admin site and the staff activity screens |

A printed token is accepted for ten hours after the seed, as any token is after
the sign-in that made it (`API_TOKEN_LIFETIME`). After that it answers 401, and
signing in again — in the app, or `POST /api/auth/login/` — gives a new one.

Sixty abstracts, a settled one with a gold standard, an inactive one, two
debates with comments, and one classification attached to nobody — the shape left
behind when somebody deletes their account and asks for their work to be kept.

### Where the abstracts come from

`local_dev/abstracts.json`, a committed snapshot of citizen-science literature
from [OpenAlex](https://openalex.org), whose metadata is CC0. Titles, abstract
texts, years, journals, citation counts and subject areas are as published, so
the classification screens show the task this project exists for.

`local_dev/fetch_abstracts.py` rebuilds that file. It is run by hand and rarely;
`seed_local` reads the snapshot and never touches the network, so seeding works
offline and twice in a row gives the same database.

**The author line and the affiliation line are invented.** The script reads an
allow-list of fields and asserts nothing else got through, and every field
OpenAlex has about *people* — authorships, author names and ids, affiliations,
corresponding authors — is dropped on download rather than later. A published
author's name is not a secret, but it is a real person's name in a test fixture
and no screen here needs it to be the right one. The DOI is kept on every
record, so the real paper is one lookup away.

## Signing in with an Ibercivis account

Off by default: with `IBERCIVIS_ACCOUNT_ISSUER` empty, `POST
/api/auth/ibercivis/` answers 404 and the button is not shown. To switch it on
you need a sign-in service to point at, and the four values it issues.

The service used here is the Ibercivis shared sign-in, which runs as a set of
containers of its own. Start it from
[`Ibercivis/citsci-federation`](https://github.com/Ibercivis/citsci-federation)
— `pnpm broker:up` in that repository brings it up at
<https://broker.localtest.me:8443/realms/citsci> — and that repository is also where
the registration for this project is declared, so the client id, the secret and
the one callback page it will accept all come from there. It is a separate
project with its own documentation; nothing in this repository needs to know
anything else about it.

**Only the service runs in that repository; this project runs here.** The
callback page its registration accepts is the address this stack serves, so the
sign-in is clicked through from here with the service up there. The half of it
that is this project's code — the token verification and its refusals — needs
no service at all: the test suite covers it with nothing running.

To point this stack at the service, lay `docker-compose.ibercivis.yml` over
it. It sets the four values the API needs and trusts the service's
certificate, which is the part below that is not obvious:

```sh
IBERCIVIS_SIGN_IN_CA=/path/to/citsci-federation/proxy/data/ca \
  docker compose -f docker-compose.local.yml -f docker-compose.ibercivis.yml up -d
```

Every `docker compose` command for this stack then names both files, in that
order. And in `react-code/.env`:

```sh
VITE_API_URL=
VITE_IBERCIVIS_ACCOUNT_ISSUER=https://broker.localtest.me:8443/realms/citsci
VITE_IBERCIVIS_ACCOUNT_CLIENT_ID=citscisort
```

Restart the dev server, and the button appears on `/login` and `/register`.

**The callback page is named in three places** — here, the service's own
registration, and the browser. They have to agree, and the browser's default is
its own origin, which is right whenever that is where the app is really served.
When it is not, `VITE_IBERCIVIS_ACCOUNT_REDIRECT_URI` in `react-code/.env` is
how to make them agree rather than a code change.

Two different failures come of a disagreement, and knowing which is which saves
an hour: the service answers `invalid_redirect_uri` straight away when the
browser's does not match its registration, and the API fails with
`invalid_grant` **after** a sign-in that looked fine when the browser's and the
API's differ from each other.

**A trailing slash on the issuer is taken off** wherever it is set, so one left
in does no harm.

**Two stacks, two networks**, and this is the part that is not obvious. Public
DNS answers the loopback for `broker.localtest.me`, so the browser finds the
service with no `/etc/hosts` line. The API container finds itself instead,
because inside a container the loopback is the container. So
`docker-compose.local.yml` gives the API and the worker

```yaml
extra_hosts:
  - "broker.localtest.me:host-gateway"
```

which points the name at the host, where the other stack publishes its port.
Without it the code redemption fails with `Connection refused` and nothing says
why.

**The service's certificate is signed by a local authority** that the
container does not trust. `pnpm broker:up` writes that authority, after the
public ones, to `proxy/data/ca/bundle.crt` in the service's repository, and
`IBERCIVIS_SIGN_IN_CA` above names that folder. The overlay mounts it on the
API and the worker and names it twice, as `REQUESTS_CA_BUNDLE` and
`SSL_CERT_FILE`.

Both variables are needed. allauth calls the service through `requests`, which
reads `REQUESTS_CA_BUNDLE`. The key fetch in `verify_id_token` goes through
Python's own `ssl`, which reads `SSL_CERT_FILE`. With either one missing, the
sign-in fails with a certificate error. The overlay names `bundle.crt`, not the
`root.crt` beside it: the bundle carries the public authorities too, so every
other HTTPS call the API makes, Google sign-in among them, still verifies.

The browser has to trust that authority too. The service's own documentation
says how.

### The refusals

Five, not four. The ID token is refused when it is signed with a key the
service does not publish, when its audience is another application, when its
issuer is not the configured address, when it has expired, and when its nonce is
not the one this browser chose for this sign-in (or is missing).

The fifth is **an address the service has not confirmed**: `email_verified` must
be exactly true. It refuses a state that should not arise — but if the service
ever hands out an unconfirmed address, those people cannot sign in here at all
rather than being asked to confirm.

### Signing in to an existing account

Set `IBERCIVIS_ACCOUNT_ONLY=True` in the local stack's `.env` and recreate
the API after applying the migrations. The same setting closes every other way
in (see "Closing every other way in" below), so linking is never on alone.
Turning it off blocks new links. Accounts already linked can still sign in
through Ibercivis.

Try an address confirmed here and at Ibercivis. Declining leaves the account
untouched. Accepting keeps its classifications and email preferences.
`IbercivisLinkAcceptance` records the versions shown at that moment even if
the profile later accepts newer ones. The wording awaits the agreed template.

### Signing in at a new address

An unused address gets a new account without a password. It meets the usual
Terms and Privacy step at `/api/auth/legal-status/` and `/api/auth/accept-legal/`.

**The username comes out as `_<8 hex>`.** This project generates usernames from
`txts[0]` of allauth's candidate list, which is the first name, and the service
sends no name — so the generated base is empty. It is unique, it is shown
nowhere, and it is the adapter this project already had doing what it already
did.

### Signing out

Signing out of an account that signed in this way ends the session at the
service too, so the next press of the button asks for a password again. The
browser goes through the service's own sign-out and comes back to
`FRONTEND_URL`. The "Log out" button of the admin does the same, and it signs the
person out of the web app too.

The service accepts that address only when it is exactly the base URL its
registration for this project declares. A trailing slash on `FRONTEND_URL` is
taken off. Any other disagreement leaves the person on the service's
`Invalid redirect uri` page instead of the home page.

The ID token from the sign-in is kept for this, in
`authentication.IbercivisIdToken`, one row per API token, and is deleted with
the token. The browser's Django session keeps it too, so the admin's "Log out"
still ends the session at the service after a sign-out in another browser.

### Closing every other way in

Set `IBERCIVIS_ACCOUNT_ONLY=True` and recreate the API. Every way in that
`apps/authentication/ibercivis_account_only.py` closes then answers 403, and the
web app shows only the Ibercivis button. The API refuses to start with it on and
`IBERCIVIS_ACCOUNT_ISSUER` empty.

**Staff reach the admin through the web app**: sign in with Ibercivis there,
then open `/admin/` in the same browser.

`python manage.py end_every_sign_in` signs everybody out, the tokens `seed_local`
printed included.

## The tests

```sh
cd api
pip install -r requirements-core.txt
SECRET_KEY=x DEBUG=True DB_NAME=u DB_USER=u DB_PASSWORD=u \
  python manage.py test --settings=config.settings_test
```

```sh
cd react-code && npm run test
```

Both run in CI on this branch — `.github/workflows/tests.yml`, on pushes here
and pull requests into here, and on nothing else. The API suite runs on an
in-memory SQLite database and an in-memory outbox, so it needs no services.

`requirements-core.txt` is what CI and the container install: the packages this
project actually imports, at the versions `requirements.txt` already pins.
`requirements.txt` itself cannot be installed from scratch anywhere else —
`bluepy==1.3.0` fails to build a wheel in a clean `python:3.12-slim-bookworm`
container, and nothing here imports it. `check-core-requirements.sh` compares
the two lists and both CI and the image build run it first, so the short list
cannot drift from the long one.

## The Ibercivis sign-in checks

Ibercivis publishes a set of browser checks that every project offering its
sign-in passes, from
[`Ibercivis/citsci-federation`](https://github.com/Ibercivis/citsci-federation),
whose ADR-0031 says what they are. They sign in through the Ibercivis button
and arrive as the same person in another application, and they sign out of
both. The workflow runs them twice:

- **`open`**, with `IBERCIVIS_ACCOUNT_ONLY` off. An existing account still signs
  in with its password, without the service, and `/register` still shows
  CitSciSort's own form.
- **`closed`**, with `IBERCIVIS_ACCOUNT_ONLY` on. The pages offer only the
  Ibercivis button, and the API refuses the password, the password reset,
  registration and Google. An existing account signs in with Ibercivis, and the
  person links it.

`.github/workflows/ibercivis-sign-in.yml` runs them on this branch, as
`tests.yml` runs the unit tests, pinned at one release
(`conformance-vX.Y.Z`). The published action starts the sign-in service, then
`ibercivis-sign-in/start.sh` brings this stack up against it with the setting
off or on, seeds it and serves the web app on 3020.
`ibercivis-sign-in/citscisort.ts` tells the checks where things are on these
pages: where to sign in, what to press, and where a person sees their own
account. It is the file to change when one of those pages changes. `/account` shows the Ibercivis account id, which is how
the checks tell that both applications met the same person.

A failing run uploads the trace and a screenshot of each failing check.

## What is blank, and not worth a minute

- **`npm run lint` is noisy on this project as it stands**, and none of it comes
  from this branch. That is why it is not a CI job.
- **The newsletter and engagement emails do not send themselves.**
  `ENGAGEMENT_EMAILS_ENABLED` is off, as it is on the server. Run
  `python manage.py send_engagement_emails --dry-run` to see what would go out.
- **The public stats snapshot** at `/.well-known/stats.json` is written by a
  scheduled job. `python manage.py write_stats_snapshot` writes it now.
- **Amazon SES is not used.** Mail goes to the catcher on port 8028.

## Two defects found on the way, neither of them this branch's

Both reproduce without any of this and are not ours to fix. They are recorded
here so the next person does not spend an afternoon on them.

**`Classification.objects.create(user=None, ...)` raises**, although the column
is nullable and the account-deletion path sets it to null.
`update_classification_counts` in `apps/classifications/signals.py` reads
`instance.user.classification_profile` for every newly created row. Deleting an
account avoids it because that path uses `.update()`, which sends no
`post_save`; adding a classification with no user in the Django admin does not.
`seed_local` makes its one unattached classification the way account deletion
does.

**A classification being created re-saves the whole of its author's profile**,
from whatever copy is cached on the user object. Two things happening at once
can therefore lose a profile edit, and a script that loads a second copy of a
profile will have it written back over. This is why `seed_local` sets profile
fields on `person.classification_profile` rather than on a fresh query.
