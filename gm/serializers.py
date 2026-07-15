from rest_framework import serializers

from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMPositionHitRate, GMTenure


class GMTenureSerializer(serializers.ModelSerializer):
    class Meta:
        model = GMTenure
        # source_notes exposed for attribution (courtesy + fair-use):
        # every curated fact here traces back to a real cited source.
        fields = ["team", "start_season", "end_season", "role", "decision_weight", "verified", "source_notes"]


class GMDraftIndexSerializer(serializers.ModelSerializer):
    is_eligible = serializers.SerializerMethodField()

    class Meta:
        model = GMDraftIndex
        fields = [
            "total_picks", "hits", "hit_rate", "surplus_per_pick",
            "percentile", "is_specialist", "is_eligible", "ineligible_reason",
        ]

    def get_is_eligible(self, obj: GMDraftIndex) -> bool:
        return obj.ineligible_reason == ""


class GMFreeAgencyIndexSerializer(serializers.ModelSerializer):
    is_eligible = serializers.SerializerMethodField()

    class Meta:
        model = GMFreeAgencyIndex
        fields = [
            "total_signings", "total_trades", "total_waiver_claims",
            "signings_hit_rate", "trades_hit_rate", "composite_index",
            "percentile", "is_specialist", "is_eligible", "ineligible_reason",
        ]

    def get_is_eligible(self, obj: GMFreeAgencyIndex) -> bool:
        return obj.ineligible_reason == ""


class GMPositionHitRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = GMPositionHitRate
        fields = ["position_group", "n", "hit_rate", "avg_surplus"]


class _NestedIndexMixin:
    """
    draft_index/fa_index are reverse OneToOne accessors — not every GM
    has a computed row on either side (e.g. a tenure with zero
    scoreable picks/signings never gets one, rather than getting a
    zero-filled row that would misrepresent "no data" as "scored
    zero"). SerializerMethodField + explicit DoesNotExist handling
    avoids relying on DRF's implicit reverse-o2o-missing behavior.
    """

    def get_draft_index(self, obj: GeneralManager) -> dict | None:
        try:
            return GMDraftIndexSerializer(obj.draft_index).data
        except GMDraftIndex.DoesNotExist:
            return None

    def get_fa_index(self, obj: GeneralManager) -> dict | None:
        try:
            return GMFreeAgencyIndexSerializer(obj.fa_index).data
        except GMFreeAgencyIndex.DoesNotExist:
            return None


class GeneralManagerListSerializer(_NestedIndexMixin, serializers.ModelSerializer):
    """List view: id/name + both index summaries, no tenure/position detail."""
    draft_index = serializers.SerializerMethodField()
    fa_index = serializers.SerializerMethodField()

    class Meta:
        model = GeneralManager
        fields = ["gm_id", "name", "draft_index", "fa_index"]


class GeneralManagerDetailSerializer(_NestedIndexMixin, serializers.ModelSerializer):
    """Detail view: adds full tenure history."""
    tenures = GMTenureSerializer(many=True, read_only=True)
    draft_index = serializers.SerializerMethodField()
    fa_index = serializers.SerializerMethodField()

    class Meta:
        model = GeneralManager
        fields = ["gm_id", "name", "tenures", "draft_index", "fa_index"]
