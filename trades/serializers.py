from rest_framework import serializers

from trades.models import GradedTrade, GradedTradeAsset, GradedTradeSide

SOURCES = [
    {"name": "nflverse trades data (Lee Sharpe)", "url": "https://github.com/nflverse/nfldata"},
    {"name": "Over The Cap contracts", "url": "https://overthecap.com"},
    {"name": "Pro Football Reference draft data", "url": "https://www.pro-football-reference.com"},
]


class GradedTradeSideSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradedTradeSide
        fields = ["team", "got", "gave",
                  "received_then", "given_then", "net_then", "grade_then",
                  "received_now", "given_now", "net_now", "grade_now",
                  "estimated", "outcome", "got_their_guy", "outcome_player", "starters"]


class GradedTradeAssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradedTradeAsset
        fields = ["gave", "received", "kind", "label", "pfr_id", "position", "age",
                  "pick_season", "pick_round", "pick_number", "conditional",
                  "value_then", "then_basis", "value_now", "now_basis",
                  "liability_then", "games_for_them", "unpriced_reason"]


class GradedTradeListSerializer(serializers.ModelSerializer):
    sides = GradedTradeSideSerializer(many=True, read_only=True)

    class Meta:
        model = GradedTrade
        fields = ["trade_id", "season", "trade_date", "teams", "verdict_then", "verdict_now",
                  "hindsight_ready", "minor", "not_graded_reason", "outcome_summary", "sides"]


class GradedTradeDetailSerializer(GradedTradeListSerializer):
    assets = GradedTradeAssetSerializer(many=True, read_only=True)
    sources = serializers.SerializerMethodField()

    class Meta(GradedTradeListSerializer.Meta):
        fields = GradedTradeListSerializer.Meta.fields + ["assets", "sources"]

    def get_sources(self, obj) -> list[dict]:
        return SOURCES
