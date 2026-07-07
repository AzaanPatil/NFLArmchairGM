from django.urls import path

from sitecontrol.views import AdminStatusView

urlpatterns = [
    path("status/", AdminStatusView.as_view(), name="sitecontrol-status"),
]
