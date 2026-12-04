"""
A stand-in for the Ibercivis sign-in service, for the tests.

It holds an RSA key, signs ID tokens with it, and answers the three requests a
sign-in makes: the discovery document, the token endpoint and the published
keys. A sign-out reads the discovery document alone, for the address of the
service's own sign-out. Nothing here reaches the network — the three
`requests`/`urlopen` calls the libraries make are patched — and nothing here is
imported by the application.

The point of signing real tokens rather than stubbing the verification is that
the refusals then come from the verification itself. A test that patched
`verify_id_token` would pass with no verification at all.
"""
import json
import time
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings as project_settings

ISSUER = 'http://ibercivis-account.invalid/realms/citsci'
CLIENT_ID = 'citscisort'
CLIENT_SECRET = 'citscisort-development-secret'
REDIRECT_URI = 'http://localhost:3020/auth/ibercivis/callback'

TOKEN_ENDPOINT = f'{ISSUER}/protocol/openid-connect/token'
JWKS_URI = f'{ISSUER}/protocol/openid-connect/certs'
USERINFO_ENDPOINT = f'{ISSUER}/protocol/openid-connect/userinfo'
END_SESSION_ENDPOINT = f'{ISSUER}/protocol/openid-connect/logout'
DISCOVERY_URL = f'{ISSUER}/.well-known/openid-configuration'

#: Google's client id during a test run. The real one is not in the environment
#: of a test run, and the ID token has to carry an audience that matches it.
GOOGLE_CLIENT_ID = 'google-client-id-for-the-test-run'


def _providers():
    """The providers as this project ships them, with two changes and no more.

    **Google's entry is the real one**, copied from `settings.py` — including
    whether it connects to an account that already holds the same address,
    which is the thing the cases about Google assert did not change. Restating
    it here would have made those cases prove only that the restatement
    behaves as written. Its credentials are replaced, because a test run has
    none.

    The Ibercivis entry is added rather than copied: a test run has no issuer
    configured, so `settings.py` declares no such provider at all.
    """
    providers = deepcopy(project_settings.SOCIALACCOUNT_PROVIDERS)
    providers['google']['APP'] = {
        'client_id': GOOGLE_CLIENT_ID,
        'secret': 'not-used-by-any-case-here',
    }
    providers['openid_connect'] = {
        'SCOPE': ['openid', 'email'],
        'APPS': [{
            'provider_id': 'ibercivis',
            'name': 'Ibercivis',
            'client_id': CLIENT_ID,
            'secret': CLIENT_SECRET,
            'settings': {'server_url': ISSUER},
        }],
    }
    return providers


#: Overridden onto the test settings by every case, so no case depends on the
#: address a deployment happens to have in its environment.
SETTINGS = dict(
    IBERCIVIS_ACCOUNT_ISSUER=ISSUER,
    IBERCIVIS_ACCOUNT_CLIENT_ID=CLIENT_ID,
    IBERCIVIS_ACCOUNT_CLIENT_SECRET=CLIENT_SECRET,
    IBERCIVIS_ACCOUNT_REDIRECT_URI=REDIRECT_URI,
    SOCIALACCOUNT_PROVIDERS=_providers(),
)

# Two keys: the one the service publishes, and one it does not. The second is
# the whole of the "another key" refusal.
SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
UNPUBLISHED_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KEY_ID = 'the-service-signing-key'


def _jwks():
    published = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(SIGNING_KEY.public_key()))
    published.update(kid=KEY_ID, use='sig', alg='RS256')
    return {'keys': [published]}


def id_token(
    *,
    subject='9f1b0c7e-0000-4000-8000-000000000001',
    email='arrival@example.invalid',
    email_verified=True,
    nonce='the-nonce-the-browser-chose',
    audience=CLIENT_ID,
    issuer=ISSUER,
    expires_in=300,
    key=None,
    algorithm='RS256',
    extra=None,
):
    """An ID token as the service would sign one, or as it would not."""
    now = int(time.time())
    claims = {
        'iss': issuer,
        'sub': subject,
        'aud': audience,
        'exp': now + expires_in,
        'iat': now,
        'email': email,
        'email_verified': email_verified,
    }
    if nonce is not None:
        claims['nonce'] = nonce
    claims.update(extra or {})
    return jwt.encode(
        claims,
        key or SIGNING_KEY,
        algorithm=algorithm,
        headers={'kid': KEY_ID},
    )


class _Response:
    """Enough of a `requests` response for the two libraries that read one."""

    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.headers = {'content-type': 'application/json'}
        self.text = json.dumps(payload)
        self.content = self.text.encode()

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f'the stand-in service answered {self.status_code}')


class Service:
    """What a case asserts about: every request the sign-in made."""

    def __init__(self):
        self.discovery_requests = []
        self.other_gets = []
        self.token_requests = []

    @property
    def userinfo_was_called(self):
        return any(url.startswith(USERINFO_ENDPOINT) for url in self.other_gets)


@contextmanager
def answering(*, token_response):
    """Patch the three places a sign-in reaches the service, and record them.

    `token_response` is what the token endpoint answers with — usually
    `{'access_token': ..., 'id_token': id_token()}`, and deliberately something
    else in the refusal cases.
    """
    service = Service()

    def on_get(url, *args, **kwargs):
        if url == DISCOVERY_URL:
            service.discovery_requests.append(url)
            return _Response({
                'issuer': ISSUER,
                'authorization_endpoint': f'{ISSUER}/protocol/openid-connect/auth',
                'token_endpoint': TOKEN_ENDPOINT,
                'userinfo_endpoint': USERINFO_ENDPOINT,
                'jwks_uri': JWKS_URI,
                'end_session_endpoint': END_SESSION_ENDPOINT,
                'token_endpoint_auth_methods_supported': [
                    'client_secret_basic',
                    'client_secret_post',
                ],
            })
        # Anything else is a request this integration should not be making,
        # `userinfo` above all. Recorded rather than refused, so the case can
        # say what happened instead of failing with a connection error.
        service.other_gets.append(url)
        return _Response({}, status_code=404)

    def on_token_request(method, url, *args, **kwargs):
        service.token_requests.append({
            'method': method,
            'url': url,
            'data': kwargs.get('data') or {},
            'auth': kwargs.get('auth'),
        })
        return _Response(token_response)

    def on_jwks(request, *args, **kwargs):
        return BytesIO(json.dumps(_jwks()).encode())

    with ExitStack() as patches:
        patches.enter_context(patch(
            'allauth.socialaccount.providers.openid_connect.views.requests.get',
            side_effect=on_get,
        ))
        patches.enter_context(patch(
            'allauth.socialaccount.providers.oauth2.client.requests.request',
            side_effect=on_token_request,
        ))
        patches.enter_context(patch('urllib.request.urlopen', side_effect=on_jwks))
        yield service


def signing_in(**token_kwargs):
    """The usual case: the service answers with an access token and an ID token."""
    return answering(token_response={
        'access_token': 'an-access-token',
        'id_token': id_token(**token_kwargs),
        'expires_in': 300,
    })
