from rest_framework import serializers

from coach.models import Coach, CoachingTreeEdge, CoachingTreeIndex, CoachRecord, CoachStint


class CoachStintSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoachStint
        fields = ["team", "start_season", "end_season", "games_coached", "wins", "losses", "ties"]


class CoachRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = CoachRecord
        fields = [
            "games_coached", "wins", "losses", "ties", "win_pct",
            "playoff_wins", "playoff_losses", "championships",
            "first_season", "last_season",
        ]


class CoachingTreeIndexSerializer(serializers.ModelSerializer):
    is_eligible = serializers.SerializerMethodField()

    class Meta:
        model = CoachingTreeIndex
        fields = [
            "num_disciples", "disciples_wins", "disciples_losses", "disciples_ties",
            "disciples_weighted_win_pct", "disciples_playoff_wins", "disciples_playoff_losses",
            "disciples_championships", "composite_index", "percentile", "is_elite",
            "is_eligible", "ineligible_reason",
        ]

    def get_is_eligible(self, obj: CoachingTreeIndex) -> bool:
        return obj.ineligible_reason == ""


class CoachingTreeEdgeSerializer(serializers.ModelSerializer):
    protege_name = serializers.CharField(source="protege.name", read_only=True)
    mentor_name = serializers.CharField(source="mentor.name", read_only=True)

    class Meta:
        model = CoachingTreeEdge
        fields = [
            "protege_name", "mentor_name", "team", "start_season", "end_season",
            "role", "source_notes", "verified",
        ]


class _NestedCoachMixin:
    """
    record/tree_index are reverse OneToOne accessors -- not every Coach
    has a computed row on either side (most coaches never appear as a
    mentor, so tree_index is the common case of "doesn't exist").
    Mirrors gm.serializers._NestedIndexMixin's explicit DoesNotExist
    handling rather than relying on DRF's implicit behavior.
    """

    def get_record(self, obj: Coach) -> dict | None:
        try:
            return CoachRecordSerializer(obj.record).data
        except CoachRecord.DoesNotExist:
            return None

    def get_tree_index(self, obj: Coach) -> dict | None:
        try:
            return CoachingTreeIndexSerializer(obj.tree_index).data
        except CoachingTreeIndex.DoesNotExist:
            return None


class CoachListSerializer(_NestedCoachMixin, serializers.ModelSerializer):
    record = serializers.SerializerMethodField()
    tree_index = serializers.SerializerMethodField()

    class Meta:
        model = Coach
        fields = ["coach_id", "name", "record", "tree_index"]


class CoachDetailSerializer(_NestedCoachMixin, serializers.ModelSerializer):
    stints = CoachStintSerializer(many=True, read_only=True)
    record = serializers.SerializerMethodField()
    tree_index = serializers.SerializerMethodField()

    class Meta:
        model = Coach
        fields = ["coach_id", "name", "stints", "record", "tree_index"]
