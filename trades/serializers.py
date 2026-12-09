from rest_framework import serializers

from trades.models import GradedTrade, GradedTradeAsset, GradedTradeSide, OutcomeReview, reviewed_summary

SOURCES = [
    {"name": "nflverse trades data (Lee Sharpe)", "url": "https://github.com/nflverse/nfldata"},
    {"name": "Over The Cap contracts", "url": "https://overthecap.com"},
    {"name": "Pro Football Reference draft data", "url": "https://www.pro-football-reference.com"},
]


class GradedTradeSideSerializer(serializers.ModelSerializer):
    """
    got_their_guy / review_note come only from a verified OutcomeReview
    (context["reviews"], keyed (trade_id, team)); until then they're null.
    The suggested_* fields are the algorithm's guess, for reviewers.
    """
    got_their_guy = serializers.SerializerMethodField()
    review_note = serializers.SerializerMethodField()

    class Meta:
        model = GradedTradeSide
        fields = ["team", "got", "gave",
                  "received_then", "given_then", "net_then", "grade_then",
                  "received_now", "given_now", "net_now", "grade_now",
                  "estimated", "outcome", "got_their_guy", "review_note",
                  "suggested_got_their_guy", "needs_review", "outcome_player", "starters"]

    def _review(self, obj):
        review = self.context.get("reviews", {}).get((obj.trade.trade_id, obj.team))
        return review if review is not None and review.verified else None

    def get_got_their_guy(self, obj) -> str | None:
        review = self._review(obj)
        return review.verdict if review else None

    def get_review_note(self, obj) -> str | None:
        review = self._review(obj)
        return review.note if review else None


class GradedTradeAssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradedTradeAsset
        fields = ["gave", "received", "kind", "label", "pfr_id", "position", "age",
                  "pick_season", "pick_round", "pick_number", "conditional",
                  "value_then", "then_basis", "value_now", "now_basis",
                  "liability_then", "games_for_them", "unpriced_reason"]


class GradedTradeListSerializer(serializers.ModelSerializer):
    sides = GradedTradeSideSerializer(many=True, read_only=True)
    outcome_summary = serializers.SerializerMethodField()

    class Meta:
        model = GradedTrade
        fields = ["trade_id", "season", "trade_date", "teams", "verdict_then", "verdict_now",
                  "hindsight_ready", "minor", "not_graded_reason", "outcome_summary",
                  "suggested_summary", "sides"]

    def get_outcome_summary(self, obj) -> str:
        reviews = [r for (tid, _), r in self.context.get("reviews", {}).items() if tid == obj.trade_id]
        return reviewed_summary(reviews, [s.team for s in obj.sides.all()])


class GradedTradeDetailSerializer(GradedTradeListSerializer):
    assets = GradedTradeAssetSerializer(many=True, read_only=True)
    sources = serializers.SerializerMethodField()

    class Meta(GradedTradeListSerializer.Meta):
        fields = GradedTradeListSerializer.Meta.fields + ["assets", "sources"]

    def get_sources(self, obj) -> list[dict]:
        return SOURCES


class OutcomeReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = OutcomeReview
        fields = ["trade_id", "team", "verdict", "player", "qb", "note", "source_notes", "verified", "updated_at"]

