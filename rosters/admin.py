from django.contrib import admin

from rosters.models import DeadMoneyEntry, DraftPickInventory, Player, RosterEntry, RosterMove, UserRosterBuild


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ["name", "position", "real_team", "age"]
    search_fields = ["name"]


@admin.register(UserRosterBuild)
class UserRosterBuildAdmin(admin.ModelAdmin):
    list_display = ["label", "user", "team", "league_year", "updated_at"]
    list_filter = ["league_year"]


@admin.register(RosterEntry)
class RosterEntryAdmin(admin.ModelAdmin):
    list_display = ["player", "build", "is_active"]
    list_filter = ["is_active"]


@admin.register(DeadMoneyEntry)
class DeadMoneyEntryAdmin(admin.ModelAdmin):
    list_display = ["player_name", "build", "year", "amount", "reason"]


@admin.register(DraftPickInventory)
class DraftPickInventoryAdmin(admin.ModelAdmin):
    list_display = ["build", "year", "round", "original_team", "current_team", "is_traded_away"]


@admin.register(RosterMove)
class RosterMoveAdmin(admin.ModelAdmin):
    list_display = ["build", "sequence", "move_type", "summary", "created_at"]
    list_filter = ["move_type"]
