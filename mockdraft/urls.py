from django.urls import path

from mockdraft import views

urlpatterns = [
    path("years/", views.YearListView.as_view(), name="mockdraft-years"),
    path("years/<int:year>/", views.YearVisibilityView.as_view(), name="mockdraft-year-visibility"),
    path("board/", views.BoardView.as_view(), name="mockdraft-board"),
    path("order/", views.OrderView.as_view(), name="mockdraft-order"),
    path("needs/", views.NeedsView.as_view(), name="mockdraft-needs"),
    path("drafts/", views.DraftListView.as_view(), name="mockdraft-drafts"),
    path("drafts/<uuid:draft_id>/", views.DraftDetailView.as_view(), name="mockdraft-draft"),
    path("drafts/<uuid:draft_id>/board/", views.DraftBoardView.as_view(), name="mockdraft-draft-board"),
    path("drafts/<uuid:draft_id>/pick/", views.DraftPickView.as_view(), name="mockdraft-draft-pick"),
    path("drafts/<uuid:draft_id>/advance/", views.DraftAdvanceView.as_view(), name="mockdraft-draft-advance"),
    path("drafts/<uuid:draft_id>/trade/", views.DraftTradeView.as_view(), name="mockdraft-draft-trade"),
    path("drafts/<uuid:draft_id>/grade/", views.DraftGradeView.as_view(), name="mockdraft-draft-grade"),
    path("shared/<uuid:draft_id>/", views.SharedDraftView.as_view(), name="mockdraft-shared"),
]
