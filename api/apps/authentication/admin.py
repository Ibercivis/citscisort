"""
With `IBERCIVIS_ACCOUNT_ONLY` on, the admin shows a person's email address and
does not change it. `ibercivis_account.copy_address` says where the address
changes instead.

With the setting on, the user admin also creates no account and sets no
password. Two of its forms set a password: the form that creates an account, and
the form that sets another account's password. Neither form asks for the old
password. So a person could sign in with that password as soon as the setting is
off. An account created in the admin would also be a CitSciSort account that
does not use Ibercivis, and the setting exists to close those. A new member of
staff signs in once with an Ibercivis account, and an admin then marks that
account as staff.

allauth's list of addresses cannot be changed or added to either. Each row says
which address an account has and whether it is confirmed, and linking an
existing account to an Ibercivis account reads both, so neither changes while
the setting is on.
"""
from allauth.account.admin import EmailAddressAdmin
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import PermissionDenied


class UserChangeFormWithoutAPasswordLink(UserChangeForm):
    """The user form without the link to the form that sets a password."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].help_text = ''


class UserAdminWithIbercivisAddress(UserAdmin):

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if settings.IBERCIVIS_ACCOUNT_ONLY:
            return (*fields, 'email')
        return fields

    def get_form(self, request, obj=None, **kwargs):
        if settings.IBERCIVIS_ACCOUNT_ONLY and obj is not None:
            kwargs['form'] = UserChangeFormWithoutAPasswordLink
        return super().get_form(request, obj, **kwargs)

    def user_change_password(self, request, id, form_url=''):
        if settings.IBERCIVIS_ACCOUNT_ONLY:
            raise PermissionDenied
        return super().user_change_password(request, id, form_url)

    def has_add_permission(self, request):
        return not settings.IBERCIVIS_ACCOUNT_ONLY and super().has_add_permission(request)


admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), UserAdminWithIbercivisAddress)


class EmailAddressAdminWithIbercivisAddress(EmailAddressAdmin):

    def has_add_permission(self, request):
        return not settings.IBERCIVIS_ACCOUNT_ONLY and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return not settings.IBERCIVIS_ACCOUNT_ONLY and super().has_change_permission(request, obj)

    # Delete stays open. Deleting a row adds no address and confirms none, and
    # the admin deletes an account only if staff may delete its addresses too.

    def get_actions(self, request):
        actions = super().get_actions(request)
        if settings.IBERCIVIS_ACCOUNT_ONLY:
            # allauth's action asks for no permission, so the ones above do
            # not remove it.
            actions.pop('make_verified', None)
        return actions


admin.site.unregister(EmailAddress)
admin.site.register(EmailAddress, EmailAddressAdminWithIbercivisAddress)
