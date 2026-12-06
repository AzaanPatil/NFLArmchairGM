from django.contrib import admin

from mockdraft.models import DraftOrderSlot, MockDraftSession, MockDraftYear, Prospect, TeamNeed


@admin.register(TeamNeed)
class TeamNeedAdmin(admin.ModelAdmin):
    list_display = ["team", "need_rank", "position_group", "need_score", "league_rank", "starter_value"]
    list_filter = ["team", "position_group"]


@admin.register(DraftOrderSlot)
class DraftOrderSlotAdmin(admin.ModelAdmin):
    list_display = ["year", "overall", "round", "pick_in_round", "current_team", "original_team",
                    "is_traded", "source", "note"]
    list_filter = ["year", "source", "round", "is_traded"]
    search_fields = ["current_team", "original_team"]


@admin.register(Prospect)
class ProspectAdmin(admin.ModelAdmin):
    list_display = ["year", "overall_rank", "name", "position", "position_group", "college", "grade"]
    list_filter = ["year", "position_group"]
    search_fields = ["name", "college"]


@admin.register(MockDraftYear)
class MockDraftYearAdmin(admin.ModelAdmin):
    """The beta switch. Saves go through the service so every flip is audit-logged."""
    list_display = ["year", "is_public", "updated_at"]

    def save_model(self, request, obj, form, change):
        from mockdraft.services import set_year_visibility
        row = set_year_visibility(request.user, obj.year, obj.is_public)
        obj.pk = row.pk          # Django admin's own change log needs the saved id


@admin.register(MockDraftSession)
class MockDraftSessionAdmin(admin.ModelAdmin):
    list_display = ["id", "year", "owner", "user_teams", "rounds", "status", "updated_at"]
    list_filter = ["year", "status"]
    readonly_fields = ["inputs", "events"]
