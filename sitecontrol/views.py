"""
sitecontrol app — Admin-tier surface. Real announcements/activity-dashboard
features land in Phase 7; this endpoint exists in Phase 1 purely to prove
the Admin tier boundary is real (403 for Guests and regular Users, 200
only for is_staff), the same way accounts.MeView proves the Guest/User one.
"""

from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView


class AdminStatusView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({
            "detail": "Admin tier confirmed.",
            "user": request.user.email or request.user.username,
        })
