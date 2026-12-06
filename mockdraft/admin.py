from django.contrib import admin

from mockdraft.models import DraftOrderSlot, Prospect, TeamNeed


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
