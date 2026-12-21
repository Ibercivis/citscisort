"""
`IBERCIVIS_ACCOUNT_ONLY`: an Ibercivis account becomes the only way in.

With the setting on, every route in `CLOSED` answers 403 with the code
`ibercivis_account_only`. With it off, each one works as it did. Nothing is
deleted or changed by turning it on — no password, no Google connection, no
account — so turning it off again is the whole of reopening.

`CLOSED` names them by the URL names the libraries give them. The inventory in
`test_ibercivis_account_only.py` fails when a new anonymous route is neither
closed nor listed as harmless.

What stays open:

- `POST /api/auth/ibercivis/` and its link step, the way in that remains.
  Linking is on when the setting is on, and only then
  (`account_link.linking_is_on`).
- Everything that needs a signed-in account already, staff screens and the
  admin included: staff reach the admin by signing in with their Ibercivis
  account in the web app, which leaves a session the admin accepts. The
  admin's two forms that set a password are the exception: `admin.py` closes
  them.
- The admin's single-use links, in `admin_sign_in_link.py`.

The setting also makes the Ibercivis account the only place where a person
changes their email address. The admin shows the address read-only
(`admin.py`), and each sign-in with an Ibercivis account copies the address of
that account (`ibercivis_account.copy_address`).

The web app asks `GET /api/auth/sign-in-options/` which of its forms to show,
and where a person changes their address.
"""
from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import render
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .ibercivis_account import configured_issuer

#: Every way in that the setting closes, by URL name.
CLOSED = frozenset({
    # Signing in with a password.
    'rest_login',
    # Registering, and the confirmation mail that completes it. Confirming an
    # address is closed too: it is what decides whether an existing account
    # can be linked, and that should not change while the setting is on.
    'rest_register',
    'rest_verify_email',
    'rest_resend_email',
    # Resetting a password, which is signing in by another name.
    'rest_password_reset',
    'rest_password_reset_confirm',
    # CitSciSort's own Google sign-in.
    'google-login',
    # The admin's password form.
    'admin:login',
})

MESSAGE = (
    'CitSciSort accounts now sign in with an Ibercivis account. '
    'Use "Sign in with Ibercivis" with the email address of your account.'
)
CODE = 'ibercivis_account_only'


class IbercivisAccountOnlyMiddleware:
    """Answers every route in `CLOSED` with a refusal while the setting is on."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not settings.IBERCIVIS_ACCOUNT_ONLY or request.resolver_match.view_name not in CLOSED:
            return None
        if request.resolver_match.view_name == 'admin:login':
            return render(request, 'admin/ibercivis_account_only.html', {
                **admin.site.each_context(request),
                'title': 'Sign in',
                'sign_in_url': f'{settings.FRONTEND_URL.rstrip("/")}/login',
            }, status=403)
        return JsonResponse({'detail': MESSAGE, 'code': CODE}, status=403)


class SignInOptionsView(APIView):
    """
    GET /api/auth/sign-in-options/

    Response: `{"ibercivis_account_only": true, "account_console_url": "..."}`
    while the setting is on, and `{"ibercivis_account_only": false}` while it
    is off. The web app reads the first to decide whether to show the password
    form, the password reset pages and the Google button. The account page
    links to the second, the page of the Ibercivis account where a person
    changes their email address.
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        if not settings.IBERCIVIS_ACCOUNT_ONLY:
            return Response({'ibercivis_account_only': False})
        return Response({
            'ibercivis_account_only': True,
            'account_console_url': f'{configured_issuer()}/account',
        })
