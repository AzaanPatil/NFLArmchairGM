from django.urls import include, path
from rest_framework.routers import DefaultRouter

from sitecontrol.views import ActivityDashboardView, AdminStatusView, AuditLogView, ModerationView, SiteAnnouncementViewSet

router = DefaultRouter()
router.register("announcements", SiteAnnouncementViewSet, basename="announcement")

urlpatterns = [
    path("status/", AdminStatusView.as_view(), name="sitecontrol-status"),
    path("dashboard/", ActivityDashboardView.as_view(), name="sitecontrol-dashboard"),
    path("audit-log/", AuditLogView.as_view(), name="sitecontrol-audit-log"),
    path("moderation/<str:mod_action>/", ModerationView.as_view(), name="sitecontrol-moderation"),
    path("", include(router.urls)),
]
