"""
The links `manage.py admin_sign_in_link` prints.

With `IBERCIVIS_ACCOUNT_ONLY` on, the admin has no password form, and staff
arrive through the web app's Ibercivis sign-in. This is for when that sign-in
cannot be reached. Only
somebody with a shell on the server can make a link, so no public route takes a
password; and the command takes an email address, so nobody needs the
generated username Django's admin would otherwise ask for.

A link works once, for `LIFETIME`, and only for an active staff account. Signing
in records the time in `last_login`, which is part of what the link is checked
against, so a link that has been used no longer matches. Opening it only asks;
the button on that page signs in. With the setting off the admin takes a
password, and there are no links.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model, login
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from django.utils.encoding import force_bytes, force_str
from django.utils.http import base36_to_int, urlsafe_base64_decode, urlsafe_base64_encode

LIFETIME = timedelta(minutes=10)


class AdminSignInLinkGenerator(PasswordResetTokenGenerator):
    """Django's password reset token, under its own salt and with a shorter
    life, so neither kind is accepted as the other."""
    key_salt = 'apps.authentication.admin_sign_in_link'

    def check_token(self, user, token):
        if not super().check_token(user, token):
            return False
        issued = base36_to_int(token.split('-')[0])
        return self._num_seconds(self._now()) - issued <= LIFETIME.total_seconds()


generator = AdminSignInLinkGenerator()


def staff_accounts():
    return get_user_model().objects.filter(is_staff=True, is_active=True)


def link_path(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return f'/admin/sign-in/{uid}/{generator.make_token(user)}/'


@require_http_methods(['GET', 'POST'])
def admin_sign_in(request, uidb64, token):
    if not settings.IBERCIVIS_ACCOUNT_ONLY:
        raise Http404
    try:
        user = staff_accounts().filter(pk=force_str(urlsafe_base64_decode(uidb64))).first()
    except (TypeError, ValueError, OverflowError):
        user = None
    if user is None or not generator.check_token(user, token):
        return HttpResponseForbidden(
            'This link has expired or has already been used. Make a new one on the server.'
        )
    if request.method == 'GET':
        return render(request, 'admin/admin_sign_in_link.html', {
            **admin.site.each_context(request),
            'title': 'Sign in',
            'account': user,
        })
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return redirect('admin:index')
