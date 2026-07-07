from django.contrib import admin

from content.models import Contract, DraftPick, PlayerValueModelVersion, Team


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ["abbreviation", "city", "name", "conference", "division"]
    list_filter = ["conference", "division"]
    search_fields = ["abbreviation", "city", "name"]


@admin.register(DraftPick)
class DraftPickAdmin(admin.ModelAdmin):
    list_display = ["season", "round", "pick", "team", "player_name", "position", "weighted_av"]
    list_filter = ["season", "position"]
    search_fields = ["player_name", "team"]


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ["player_name", "team", "position", "aav", "years_remaining", "signed_year"]
    list_filter = ["position"]
    search_fields = ["player_name", "team"]


@admin.register(PlayerValueModelVersion)
class PlayerValueModelVersionAdmin(admin.ModelAdmin):
    list_display = ["trained_at", "n_samples", "cv_mae", "cap_now", "is_active"]
    list_filter = ["is_active"]
