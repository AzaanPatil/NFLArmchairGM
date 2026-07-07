"""
accounts app views — the Guest/User tier boundary made concrete.

MeView is deliberately AllowAny: it's how a Guest and a logged-in User
hit the exact same endpoint and get different, correctly-scoped
responses, which is the pattern the React frontend uses everywhere to
decide what to render.
"""

from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import UserSerializer


class MeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"is_authenticated": False, "user": None})
        return Response({
            "is_authenticated": True,
            "user": UserSerializer(request.user).data,
        })


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.contrib.auth import logout
        logout(request)
        return Response({"detail": "Logged out."})
