from django.contrib import admin

from mockdraft.models import Prospect


@admin.register(Prospect)
class ProspectAdmin(admin.ModelAdmin):
    list_display = ["year", "overall_rank", "name", "position", "position_group", "college", "grade"]
    list_filter = ["year", "position_group"]
    search_fields = ["name", "college"]
