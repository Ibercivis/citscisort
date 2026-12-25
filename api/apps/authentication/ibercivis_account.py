"""
Signing in with an Ibercivis account.

A second way in beside the email and password this project already had, and
beside Google. The Ibercivis sign-in service is an OpenID Connect provider: the
React app sends the person there, gets an authorization code back in the
browser, and posts that code to `POST /api/auth/ibercivis/`. This API redeems
the code with its own client secret, checks the ID token the service answers
with, and replies with the same `{"key": ...}` a password sign-in replies with.
Nothing downstream of sign-in changes.

The four `IBERCIVIS_ACCOUNT_*` settings this reads are declared and explained
in `config/settings.py`. Nothing about the service is written into this file.

What this module exists for, in one line each:

- `IbercivisAccountAdapter` — the pinned django-allauth reads an account's
  details from a second, unsigned `userinfo` request. This reads them from the
  ID token instead, and verifies it.
- `verify_id_token` — the verification, which no release of this allauth does:
  signature against the published keys, issuer, audience, expiry and the nonce
  the browser chose.
- `KEPT_CLAIMS` — three claims are kept and everything else in the token is
  dropped, so what this project stores about a person does not grow when the
  service adds a claim.
- `VerifierForwardingClient` — dj-rest-auth redeems a code without a PKCE
  verifier. The code was obtained in a browser, so the service requires one.
- `IbercivisAccountLoginSerializer` — only a code is accepted, never a token
  handed in from outside.
- `copy_address` — with `IBERCIVIS_ACCOUNT_ONLY` on, each sign-in copies the
  address of the Ibercivis account, because a person changes it only there.
- `IbercivisAccountLogoutView` — signing out here signs out of the service too.
  Without that, the next person to press the button on a shared computer is
  signed straight back in as the last one, with no password asked.
- `admin_logout` — the same for the admin's own "Log out" button.
"""
import logging
from urllib.parse import urlencode

import jwt
import requests
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.client import OAuth2Client, OAuth2Error
from allauth.socialaccount.providers.openid_connect.views import OpenIDConnectAdapter
from dj_rest_auth.registration.serializers import SocialLoginSerializer
from dj_rest_auth.registration.views import SocialLoginView
from dj_rest_auth.views import LogoutView
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model, login as django_login
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .account_link import AcceptLinkSerializer, LinkRequired, UNAVAILABLE, existing_account
from .models import IbercivisIdToken
from .tokens import ExpiringTokenAuthentication

logger = logging.getLogger(__name__)

#: Everything this project keeps out of the ID token. `sub` is the account's
#: permanent identifier at the service and the only thing this project keys on;
#: the address and its verified flag are what allauth needs to make an
#: `EmailAddress` row, which is what password reset and every email this
#: project sends depend on.
#:
#: Anything else the token carries is dropped on purpose, including which way
#: the person signed in at the service. That is the service's business, it can
#: change between two sign-ins of the same person, and storing it would make
#: this project's rows depend on a claim nobody here decides.
KEPT_CLAIMS = ('sub', 'email', 'email_verified')

#: The signing algorithm this project accepts. Named rather than read off the
#: token, because `algorithms` is what stops a token from choosing `none` or an
#: HMAC keyed on something the attacker supplies.
SIGNING_ALGORITHMS = ('RS256',)


def configured_issuer():
    """The service's address, without a trailing slash.

    This value is **compared**, not just fetched: the ID token's `iss` carries
    no trailing slash and the check on it is an exact match, so an address
    pasted with one would refuse every arrival for a reason nothing names, and
    the discovery URL would come out double-slashed. `settings.py` strips it on
    the way in; this strips it on the way out, so a deployment that sets the
    setting some other way is covered too.
    """
    return settings.IBERCIVIS_ACCOUNT_ISSUER.rstrip('/')


def verify_id_token(id_token, *, jwks_uri, issuer, audience, nonce):
    """Check an ID token and return its claims, or raise `OAuth2Error`.

    Five things are checked, and each one is a way in if it is not:

    - the **signature**, against a key fetched from `jwks_uri` and chosen by
      the token's own `kid`;
    - the **issuer**, against the configured address rather than against
      anything the token or the discovery document says about itself;
    - the **audience**, which must be this project's client id, so a token
      minted for another application is refused;
    - the **expiry**, plus the presence of the claims that make the rest
      meaningful;
    - the **nonce**, which the browser chose for this one sign-in, so a token
      obtained from somewhere else cannot be passed off as the result of it.

    The keys are fetched per sign-in rather than cached in this process. It is
    one request against the service on a path a person is already waiting on,
    and the alternative — a cache in each gunicorn worker — would keep serving
    a key the service has rotated away.
    """
    try:
        signing_key = jwt.PyJWKClient(jwks_uri).get_signing_key_from_jwt(id_token)
    except jwt.exceptions.PyJWKClientError as error:
        raise OAuth2Error('Could not read the signing keys of the Ibercivis sign-in service') from error

    try:
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=list(SIGNING_ALGORITHMS),
            audience=audience,
            issuer=issuer,
            options={'require': ['exp', 'iat', 'iss', 'aud', 'sub']},
        )
    except jwt.PyJWTError as error:
        raise OAuth2Error('The Ibercivis sign-in service returned an ID token this API refused') from error

    # Checked here and not by `jwt.decode`, which has no notion of a nonce.
    # `nonce` is falsy when the browser sent none, and an ID token with no
    # nonce in it is refused for the same reason as one with the wrong nonce:
    # nothing then ties it to this sign-in.
    if not nonce or claims.get('nonce') != nonce:
        raise OAuth2Error('The ID token does not belong to this sign-in')

    # The address is this project's account key, so an address the service has
    # not confirmed must not become one. The service verifies an address before
    # it lets anybody finish signing in, so this refuses a state that should
    # not arise rather than an ordinary person.
    if claims.get('email_verified') is not True or not claims.get('email'):
        raise OAuth2Error('The Ibercivis sign-in service did not confirm this address')

    return claims


def copy_address(user, email):
    """With `IBERCIVIS_ACCOUNT_ONLY` on, give `user` the address of their
    Ibercivis account, which `email` is.

    The setting closes every way to change an address here, so a person changes
    it in their Ibercivis account, which confirms it before it changes. allauth
    copies the address only when a sign-in creates the account, so this copies
    it at every sign-in after that.

    An address that differs only in letter case is the same address, and stays
    as it is while its confirmed row is there. If staff deleted that row in the
    admin, this sign-in writes it again. If another account here has the
    address in either table, in any letter case, nothing changes, and a warning
    names both accounts. If another account takes the address during the
    sign-in, nothing changes either, and a warning names this account.

    The account keeps one `EmailAddress` row, for the new address. It is
    confirmed and primary, as allauth records the address of an account that a
    sign-in creates: `verify_id_token` refuses an address the service has not
    confirmed.
    """
    if not settings.IBERCIVIS_ACCOUNT_ONLY:
        return
    if (user.email.lower() == email.lower()
            and EmailAddress.objects.filter(user=user, email__iexact=email, verified=True).exists()):
        return
    holder = (
        get_user_model().objects.filter(email__iexact=email).exclude(pk=user.pk)
        .values_list('pk', flat=True).first()
        or EmailAddress.objects.filter(email__iexact=email).exclude(user=user)
        .values_list('user_id', flat=True).first()
    )
    if holder:
        # The account ids, not the address: the log is no place for it.
        logger.warning(
            'Kept the address of account %s: its Ibercivis account has a new '
            'address, and account %s already has that address.', user.pk, holder,
        )
        return
    try:
        with transaction.atomic():
            user.email = email
            user.save(update_fields=['email'])
            EmailAddress.objects.filter(user=user).delete()
            EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    except IntegrityError:
        # Another account took the address after the check above.
        user.refresh_from_db(fields=['email'])
        logger.warning(
            'Kept the address of account %s: another account took the new '
            'address during the sign-in.', user.pk,
        )


class VerifierForwardingClient(OAuth2Client):
    """Redeems the code with the PKCE verifier the browser kept.

    dj-rest-auth calls `get_access_token(code)` and passes no verifier, because
    in its usual flow the code was obtained by this process and the verifier is
    in the session. Here the browser obtained it, so the verifier arrives in the
    request body and the serializer below puts it on the request.
    """

    def get_access_token(self, code, pkce_code_verifier=None):
        verifier = pkce_code_verifier or getattr(self.request, 'ibercivis_code_verifier', None)
        return super().get_access_token(code, pkce_code_verifier=verifier)


class IbercivisAccountAdapter(OpenIDConnectAdapter):
    """The Ibercivis sign-in service, read from the ID token it signs.

    Two things it changes about the adapter it inherits from:

    - **It is built with one argument.** dj-rest-auth does
      `adapter_class(request)`; allauth's OpenID Connect adapter also wants the
      id of the provider entry it belongs to, which is fixed here.
    - **`complete_login` reads the ID token.** The inherited one makes a second
      request to `userinfo` and takes the account's details out of the answer,
      which carries no signature. That answer arrives over TLS from the
      service, so it is not forgeable in transit — but it also cannot be shown
      to have come from the service at all, which is the whole reason an ID
      token is signed. This one never calls `userinfo`.
    """
    client_class = VerifierForwardingClient

    def __init__(self, request):
        super().__init__(request, settings.IBERCIVIS_ACCOUNT_PROVIDER_ID)

    def complete_login(self, request, app, token, response, **kwargs):
        id_token = response.get('id_token') if isinstance(response, dict) else None
        if not id_token:
            # Refused rather than raising an AttributeError three frames deeper.
            raise OAuth2Error('The Ibercivis sign-in service returned no ID token')

        claims = verify_id_token(
            id_token,
            jwks_uri=self.openid_config['jwks_uri'],
            issuer=configured_issuer(),
            audience=app.client_id,
            nonce=getattr(request, 'ibercivis_nonce', None),
        )
        # Kept whole for signing out, once the view below has an API token to
        # keep it against. The account itself gets only `KEPT_CLAIMS`.
        request.ibercivis_id_token = id_token
        request.ibercivis_expiry = int(claims['exp'])
        request.ibercivis_email = claims['email']
        kept = {claim: claims[claim] for claim in KEPT_CLAIMS if claim in claims}
        return self.get_provider().sociallogin_from_response(request, kept)


class IbercivisAccountLoginSerializer(SocialLoginSerializer):
    """Only an authorization code, and only with the verifier and nonce.

    `access_token` and `id_token` are removed, so nothing a caller already
    holds can be handed in: this endpoint accepts a code it can redeem itself
    and nothing else. `code_verifier` and `nonce` are what the browser kept
    when it started the sign-in, and both are required.
    """
    access_token = None
    id_token = None

    code = serializers.CharField(write_only=True)
    code_verifier = serializers.CharField(write_only=True)
    nonce = serializers.CharField(write_only=True)

    def get_social_login(self, adapter, app, token, response):
        login = super().get_social_login(adapter, app, token, response)
        known = SocialAccount.objects.select_related('user').filter(
            provider=settings.IBERCIVIS_ACCOUNT_PROVIDER_ID, uid=login.account.uid,
        ).first()
        if known:
            if not known.user.is_active:
                raise serializers.ValidationError('This account is inactive.')
            return login

        claims = login.account.extra_data
        user = existing_account(claims['email'])
        if user:
            request = self._get_request()
            raise LinkRequired(user, claims, request.ibercivis_id_token, request.ibercivis_expiry)
        return login

    def validate(self, attrs):
        # The adapter and the client are built by dj-rest-auth, which hands
        # neither of them the request body. The request object is the one thing
        # all three of them hold.
        request = self._get_request()
        request.ibercivis_code_verifier = attrs['code_verifier']
        request.ibercivis_nonce = attrs['nonce']
        try:
            return super().validate(attrs)
        except OAuth2Error as error:
            # dj-rest-auth catches this around the code redemption and not
            # around `complete_login`, so a refused ID token would otherwise
            # leave this endpoint as a 500. Every refusal is a bad request:
            # what arrived could not be trusted.
            logger.warning('Refused an Ibercivis account sign-in: %s', error)
            raise serializers.ValidationError(str(error)) from error


class IbercivisAccountLoginView(SocialLoginView):
    """
    POST /api/auth/ibercivis/

    Exchanges an authorization code from the Ibercivis sign-in service for this
    API's own token.

    Request body:
        {"code": "...", "code_verifier": "...", "nonce": "..."}

    Response: `{"key": "..."}`, the same as `POST /api/auth/login/`.

    A confirmed existing account can receive a 202 offer to link instead.
    """
    adapter_class = IbercivisAccountAdapter
    client_class = VerifierForwardingClient
    serializer_class = IbercivisAccountLoginSerializer
    permission_classes = [AllowAny]
    # An existing token must not record daily activity before a decision.
    authentication_classes = [ExpiringTokenAuthentication, SessionAuthentication]

    def post(self, request, *args, **kwargs):
        # Nothing to sign in to until somebody has configured the service, and
        # a 404 says that better than the 500 an empty address would produce.
        # This branch is deployable before the credentials exist.
        if not settings.IBERCIVIS_ACCOUNT_ISSUER:
            raise Http404('Signing in with an Ibercivis account is not configured')
        try:
            return super().post(request, *args, **kwargs)
        except LinkRequired as pending:
            return Response(pending.offer, status=202, headers={'Cache-Control': 'no-store'})

    def login(self):
        super().login()
        copy_address(self.user, self.request.ibercivis_email)
        # One per API token, and the token is one per person: a second sign-in
        # replaces the first one's, wherever it was made.
        IbercivisIdToken.objects.update_or_create(
            token=self.token,
            defaults={'id_token': self.request.ibercivis_id_token},
        )
        # The admin's session is this browser's own, and outlives the API token.
        self.request.session['ibercivis_id_token'] = self.request.ibercivis_id_token

    @property
    def callback_url(self):
        # The one page the service may send a code back to. It is read here
        # rather than fixed on the class so that a deployment changes it in its
        # own environment — and it has to be the same string the browser put in
        # the authorization request, because the service compares them.
        return settings.IBERCIVIS_ACCOUNT_REDIRECT_URI


class AcceptIbercivisLinkView(IbercivisAccountLoginView):
    """Issue the usual API token only after the link and acceptance succeed."""
    serializer_class = AcceptLinkSerializer

    def post(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                return super().post(request, *args, **kwargs)
        except IntegrityError as error:
            # A concurrent sign-in may have claimed this subject.
            raise serializers.ValidationError(UNAVAILABLE) from error

    def login(self):
        super().login()
        # Every later sign-in opens a Django session through allauth, and the
        # admin reads it. This one never passes through allauth's sign-in, so
        # without this a staff member would sign in twice to reach the admin.
        django_login(self.request, self.user, backend='django.contrib.auth.backends.ModelBackend')
        # Again: `django_login` empties a session another account had open here.
        self.request.session['ibercivis_id_token'] = self.request.ibercivis_id_token


#: How long a sign-out waits for the service's discovery document, in seconds.
#: The sign-in's own fetch, inside allauth, has no limit; a sign-out has already
#: deleted the API token and should not hang on a service that does not answer.
SIGN_OUT_DISCOVERY_TIMEOUT = 5


def service_sign_out_url(id_token):
    """Where the browser goes to end its session at the service, or `None`.

    `id_token_hint` is what spares the person the service's "Do you want to log
    out?" page; without it the service is required to ask. The way back is this
    project's home page, which is the one address the service's registration
    for this project accepts after a sign-out, compared exactly, so without a
    trailing slash.

    `None` when the service is not configured or cannot be reached. The API
    token is already gone by then, so this project is signed out either way.
    """
    if not settings.IBERCIVIS_ACCOUNT_ISSUER:
        return None
    try:
        discovery = requests.get(
            f'{configured_issuer()}/.well-known/openid-configuration',
            timeout=SIGN_OUT_DISCOVERY_TIMEOUT,
        )
        discovery.raise_for_status()
        endpoint = discovery.json()['end_session_endpoint']
    except (requests.RequestException, ValueError, KeyError) as error:
        logger.warning('Could not find the Ibercivis sign-out address: %r', error)
        return None
    return endpoint + '?' + urlencode({
        'id_token_hint': id_token,
        'post_logout_redirect_uri': settings.FRONTEND_URL.rstrip('/'),
    })


class IbercivisAccountLogoutView(LogoutView):
    """
    POST /api/auth/logout/

    dj-rest-auth's sign-out, which deletes this API's token, with one addition:
    an account that signed in with Ibercivis is also told where to end its
    session at the service.

    Response: `{"detail": "...", "redirect_url": "..."}`. `redirect_url` is
    there only for an account that signed in with Ibercivis, and the React app
    sends the browser to it. Every other account is answered as before.
    """
    # A token past its lifetime is accepted here and nowhere else: signing out
    # is what ends it, and a refusal would skip the service's sign-out.
    authentication_classes = [TokenAuthentication, SessionAuthentication]

    def logout(self, request):
        # Read first: deleting the API token deletes the ID token with it.
        kept = IbercivisIdToken.objects.filter(token__user_id=request.user.pk).first()
        id_token = kept.id_token if kept else None

        response = super().logout(request)

        if id_token:
            url = service_sign_out_url(id_token)
            if url:
                response.data['redirect_url'] = url
        return response


@require_POST
def admin_logout(request):
    """The admin's own sign-out, which also signs out of the service.

    The browser posts the admin's form itself, so the answer is a redirect to
    the service and not the address `IbercivisAccountLogoutView` gives the web
    app. An account with no Ibercivis sign-in to end, or a service that cannot
    be reached, gets the admin's "Logged out" page.
    """
    kept = IbercivisIdToken.objects.select_related('token').filter(
        token__user_id=request.user.pk,
    ).first()
    # Read first: the sign-out empties the session.
    id_token = request.session.get('ibercivis_id_token') or (kept and kept.id_token)

    response = admin.site.logout(request)

    if kept:
        # Without this the web app in the same browser stays signed in.
        kept.token.delete()
    url = service_sign_out_url(id_token) if id_token else None
    return redirect(url) if url else response
