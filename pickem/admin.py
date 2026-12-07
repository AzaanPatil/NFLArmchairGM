from django.contrib import admin

from pickem.models import Game, League, LeagueMembership, Pick, PickemSeason


class LeagueMembershipInline(admin.TabularInline):
    model = LeagueMembership
    raw_id_fields = ["user"]
    extra = 0


@admin.register(League)
class LeagueAdmin(admin.ModelAdmin):
    """Admins can rename or delete a league with an offensive name."""
    list_display = ["name", "owner", "is_public", "invite_code", "created_at"]
    list_filter = ["is_public"]
    search_fields = ["name", "invite_code"]
    raw_id_fields = ["owner"]
    inlines = [LeagueMembershipInline]


@admin.register(Pick)
class PickAdmin(admin.ModelAdmin):
    list_display = ["game", "owner", "guest_token", "picked_team", "guess_home", "guess_away",
                    "result", "points", "bonus"]
    list_filter = ["game__season", "game__week", "result"]
    search_fields = ["owner__username", "picked_team"]
    raw_id_fields = ["game", "owner"]


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = ["season", "season_type", "week", "round", "kickoff", "kickoff_tbd", "away_team", "away_score",
                    "home_team", "home_score", "status", "synced_at"]
    list_filter = ["season", "season_type", "week", "status"]
    search_fields = ["away_team", "home_team", "espn_id"]


@admin.register(PickemSeason)
class PickemSeasonAdmin(admin.ModelAdmin):
    """The beta switch. Saves go through the service so every flip is audit-logged."""
    list_display = ["year", "is_public", "updated_at"]

    def save_model(self, request, obj, form, change):
        from pickem.services import set_season_visibility
        row = set_season_visibility(request.user, obj.year, obj.is_public)
        obj.pk = row.pk
