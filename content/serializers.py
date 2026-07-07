from rest_framework import serializers

from content.models import Contract, DraftPick, Team


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["abbreviation", "name", "city", "conference", "division"]


class DraftPickSerializer(serializers.ModelSerializer):
    class Meta:
        model = DraftPick
        fields = [
            "season", "round", "pick", "team", "player_name", "position",
            "college", "hof", "age", "allpro", "probowls",
            "weighted_av", "career_av", "games",
        ]


class ContractSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contract
        fields = [
            "player_name", "team", "position", "age", "years",
            "years_remaining", "total_value", "guaranteed", "aav",
            "signed_year", "contract_type",
        ]
