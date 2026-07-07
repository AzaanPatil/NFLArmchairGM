from django.urls import path

from accounts.views import LogoutView, MeView

urlpatterns = [
    path("me/", MeView.as_view(), name="accounts-me"),
    path("logout/", LogoutView.as_view(), name="accounts-logout"),
]
