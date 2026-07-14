from django.contrib import admin

from gm.models import GeneralManager, GMTenure


@admin.register(GeneralManager)
class GeneralManagerAdmin(admin.ModelAdmin):
    list_display = ["gm_id", "name"]
    search_fields = ["gm_id", "name"]


@admin.register(GMTenure)
class GMTenureAdmin(admin.ModelAdmin):
    list_display = ["gm", "team", "start_season", "end_season", "role", "decision_weight", "verified"]
    list_filter = ["team", "role", "verified"]
    search_fields = ["gm__name", "team"]
