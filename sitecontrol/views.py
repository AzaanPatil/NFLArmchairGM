"""
sitecontrol app — the Admin tier's custom surface (see the app
docstring in models.py). AdminStatusView (Phase 1) proved the tier
boundary is real; everything below is the actual Phase 7 feature set:
announcements (public read, Admin write), the activity dashboard, and
moderation actions — all IsAdminUser except reading published
announcements, which is AllowAny (Guests/Users should see site news).
"""

from __future__ import annotations

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from sitecontrol import services
from sitecontrol.models import AdminActionLog, SiteAnnouncement
from sitecontrol.serializers import AdminActionLogSerializer, SiteAnnouncementSerializer


class AdminStatusView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({
            "detail": "Admin tier confirmed.",
            "user": request.user.email or request.user.username,
        })


class SiteAnnouncementViewSet(viewsets.ModelViewSet):
    serializer_class = SiteAnnouncementSerializer
    http_method_names = ["get", "post", "delete"]

    def get_permissions(self):
        return [AllowAny()] if self.action in ("list", "retrieve") else [IsAdminUser()]

    def get_queryset(self):
        qs = SiteAnnouncement.objects.all()
        # Non-admins only ever see published announcements
        if not (self.request.user.is_authenticated and self.request.user.is_staff):
            qs = qs.filter(is_published=True)
        return qs

    def create(self, request, *args, **kwargs):
        ann = services.post_announcement(request.user, request.data.get("title", ""), request.data.get("body", ""))
        return Response(SiteAnnouncementSerializer(ann).data, status=201)


class ActivityDashboardView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        days = int(request.query_params.get("days", 7))
        return Response(services.activity_dashboard(days=days))


class AuditLogView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        logs = AdminActionLog.objects.all()[:100]
        return Response(AdminActionLogSerializer(logs, many=True).data)


class ModerationView(APIView):
    """POST /api/sitecontrol/moderation/<action>/ — action in hide-post, unhide-post, ban-user, unban-user."""
    permission_classes = [IsAdminUser]

    _ACTIONS = {
        "hide-post": ("post_id", services.hide_post),
        "unhide-post": ("post_id", services.unhide_post),
        "ban-user": ("user_id", services.ban_user),
        "unban-user": ("user_id", services.unban_user),
    }

    def post(self, request, mod_action=None):
        if mod_action not in self._ACTIONS:
            return Response({"detail": f"Unknown moderation action '{mod_action}'."}, status=404)
        id_field, fn = self._ACTIONS[mod_action]
        target_id = request.data.get(id_field)
        if not target_id:
            return Response({"detail": f"{id_field} is required."}, status=400)
        try:
            fn(request.user, int(target_id))
        except (ValueError, ObjectDoesNotExist) as e:
            return Response({"detail": str(e) or "Not found."}, status=400)
        return Response({"detail": f"{mod_action} applied."})
