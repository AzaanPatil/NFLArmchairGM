from django.contrib import admin

from sitecontrol.models import AdminActionLog, SiteAnnouncement


@admin.register(SiteAnnouncement)
class SiteAnnouncementAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "is_published", "created_at"]
    list_filter = ["is_published"]
    search_fields = ["title"]


@admin.register(AdminActionLog)
class AdminActionLogAdmin(admin.ModelAdmin):
    list_display = ["action_type", "admin_user", "target_description", "created_at"]
    list_filter = ["action_type"]
    readonly_fields = [f.name for f in AdminActionLog._meta.fields]   # audit log is append-only, not editable

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
