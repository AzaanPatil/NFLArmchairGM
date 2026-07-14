from django.contrib import admin

from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMTenure


@admin.register(GeneralManager)
class GeneralManagerAdmin(admin.ModelAdmin):
    list_display = ["gm_id", "name"]
    search_fields = ["gm_id", "name"]


@admin.register(GMTenure)
class GMTenureAdmin(admin.ModelAdmin):
    list_display = ["gm", "team", "start_season", "end_season", "role", "decision_weight", "verified"]
    list_filter = ["team", "role", "verified"]
    search_fields = ["gm__name", "team"]


@admin.register(GMDraftIndex)
class GMDraftIndexAdmin(admin.ModelAdmin):
    list_display = ["gm", "total_picks", "hits", "hit_rate", "surplus_per_pick", "percentile", "is_specialist"]
    list_filter = ["is_specialist"]
    search_fields = ["gm__name"]


@admin.register(GMFreeAgencyIndex)
class GMFreeAgencyIndexAdmin(admin.ModelAdmin):
    list_display = ["gm", "total_signings", "total_trades", "total_waiver_claims",
                     "signings_hit_rate", "trades_hit_rate", "composite_index", "percentile", "is_specialist"]
    list_filter = ["is_specialist"]
    search_fields = ["gm__name"]
