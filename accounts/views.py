"""
accounts app views — the Guest/User tier boundary made concrete.

MeView is deliberately AllowAny: it's how a Guest and a logged-in User
hit the exact same endpoint and get different, correctly-scoped
responses, which is the pattern the React frontend uses everywhere to
decide what to render.
"""

from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import UserSerializer
from accounts.services import DisplayNameError, set_display_name


# What each sign-in provider needs before its button can work (Phase 14.1).
# Google: a client id and secret. Apple: also a key id and the .p8 private
# key (deferred until there's a budget for the Apple Developer Program).
_PROVIDER_KEYS = {
    "google": [("APP", "client_id"), ("APP", "secret")],
    "apple": [("APP", "client_id"), ("APP", "secret"), ("APP", "key"), ("settings", "certificate_key")],
}


def login_providers() -> list[str]:
    """Providers whose keys are all set, in button order. Unset ones get no button."""
    from django.conf import settings

    configured = []
    for name, keys in _PROVIDER_KEYS.items():
        conf = settings.SOCIALACCOUNT_PROVIDERS.get(name, {})
        if all(conf.get(section, {}).get(key) for section, key in keys):
            configured.append(name)
    return configured


class MeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"is_authenticated": False, "user": None, "login_providers": login_providers()})
        return Response({
            "is_authenticated": True,
            "user": UserSerializer(request.user).data,
        })

    def patch(self, request):
        """PATCH {"display_name": "..."} — the name other fans see (Phase 13.3)."""
        if not request.user.is_authenticated:
            raise NotAuthenticated()
        if "display_name" not in request.data:
            raise ValidationError({"detail": "Send display_name."})
        try:
            set_display_name(request.user, request.data["display_name"])
        except DisplayNameError as e:
            raise ValidationError({"detail": str(e)})
        return Response({"is_authenticated": True, "user": UserSerializer(request.user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.contrib.auth import logout
        logout(request)
        return Response({"detail": "Logged out."})
