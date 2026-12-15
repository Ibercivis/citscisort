from django.urls import path
from .ibercivis_account_only import SignInOptionsView
from .ibercivis_account import AcceptIbercivisLinkView, IbercivisAccountLoginView
from .views import (
    DeleteAccountView, GoogleLoginView, LegalStatusView, AcceptLegalView,
    CSRFTokenView,
)

urlpatterns = [
    path('csrf/', CSRFTokenView.as_view(), name='csrf-token'),
    path('sign-in-options/', SignInOptionsView.as_view(), name='sign-in-options'),
    path('delete-account/', DeleteAccountView.as_view(), name='delete-account'),
    path('google/', GoogleLoginView.as_view(), name='google-login'),
    path('legal-status/', LegalStatusView.as_view(), name='legal-status'),
    path('accept-legal/', AcceptLegalView.as_view(), name='accept-legal'),
    # Answers 404 where the Ibercivis sign-in service has not been configured,
    # which the view decides per request. Deciding it here instead would read
    # the setting once at import and bake the answer into the URL map.
    path('ibercivis/link/', AcceptIbercivisLinkView.as_view(), name='ibercivis-link'),
    path('ibercivis/', IbercivisAccountLoginView.as_view(), name='ibercivis-login'),
]
