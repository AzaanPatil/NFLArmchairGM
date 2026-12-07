from django.urls import path

from pickem import views

urlpatterns = [
    path("rules/", views.RulesView.as_view()),
    path("seasons/", views.SeasonListView.as_view()),
    path("seasons/<int:year>/", views.SeasonVisibilityView.as_view()),
    path("week/", views.WeekView.as_view()),
    path("picks/", views.PickView.as_view()),
    path("picks/<int:game_id>/", views.PickDetailView.as_view()),
    path("me/", views.MyRecordView.as_view()),
    path("leaderboard/", views.LeaderboardView.as_view()),
]
