from django.contrib import admin

from coach.models import Coach, CoachingTreeEdge, CoachingTreeIndex, CoachRecord, CoachStint


@admin.register(Coach)
class CoachAdmin(admin.ModelAdmin):
    list_display = ["coach_id", "name"]
    search_fields = ["coach_id", "name"]


@admin.register(CoachStint)
class CoachStintAdmin(admin.ModelAdmin):
    list_display = ["coach", "team", "start_season", "end_season", "games_coached", "wins", "losses", "ties"]
    list_filter = ["team"]
    search_fields = ["coach__name", "team"]


@admin.register(CoachRecord)
class CoachRecordAdmin(admin.ModelAdmin):
    list_display = ["coach", "games_coached", "wins", "losses", "ties", "win_pct", "playoff_wins", "championships"]
    search_fields = ["coach__name"]


@admin.register(CoachingTreeEdge)
class CoachingTreeEdgeAdmin(admin.ModelAdmin):
    list_display = ["protege", "mentor", "team", "start_season", "end_season", "role", "verified"]
    list_filter = ["role", "verified", "team"]
    search_fields = ["protege__name", "mentor__name"]


@admin.register(CoachingTreeIndex)
class CoachingTreeIndexAdmin(admin.ModelAdmin):
    list_display = ["coach", "num_disciples", "disciples_weighted_win_pct", "disciples_championships",
                     "composite_index", "percentile", "is_elite"]
    list_filter = ["is_elite"]
    search_fields = ["coach__name"]
