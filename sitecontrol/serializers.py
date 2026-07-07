from rest_framework import serializers

from sitecontrol.models import AdminActionLog, SiteAnnouncement


class SiteAnnouncementSerializer(serializers.ModelSerializer):
    author_email = serializers.CharField(source="author.email", read_only=True)

    class Meta:
        model = SiteAnnouncement
        fields = ["id", "title", "body", "author_email", "is_published", "created_at"]
        read_only_fields = ["author_email", "created_at"]


class AdminActionLogSerializer(serializers.ModelSerializer):
    admin_email = serializers.CharField(source="admin_user.email", read_only=True)

    class Meta:
        model = AdminActionLog
        fields = ["id", "admin_email", "action_type", "target_description", "detail", "created_at"]
