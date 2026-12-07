from rest_framework import serializers

from accounts.models import User


class UserSerializer(serializers.ModelSerializer):
    """The signed-in user's own view of their account (never shown to others)."""

    tier = serializers.CharField(read_only=True)
    public_name = serializers.CharField(read_only=True)
    badges = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "display_name", "public_name", "badges",
                  "tier", "date_joined"]

    def get_badges(self, obj: User):
        from pickem.services import badges_for
        return badges_for([obj.pk]).get(obj.pk, [])
