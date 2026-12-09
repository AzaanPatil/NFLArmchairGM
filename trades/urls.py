from django.urls import include, path
from rest_framework.routers import DefaultRouter

from trades.views import GradedTradeViewSet, GradeHypotheticalTradeView

router = DefaultRouter()
router.register("", GradedTradeViewSet, basename="gradedtrade")

urlpatterns = [
    path("grade/", GradeHypotheticalTradeView.as_view(), name="trade-grade"),
    path("famous/", GradedTradeViewSet.as_view({"get": "famous"}), name="trade-famous"),
    path("", include(router.urls)),
]
