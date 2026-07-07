from rest_framework import serializers

from accounts.models import User


class UserSerializer(serializers.ModelSerializer):
    tier = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "tier", "date_joined"]
