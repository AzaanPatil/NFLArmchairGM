from rest_framework import serializers

from trades.models import (
    GradedTrade, GradedTradeAsset, GradedTradeSide, MediaGrade, OutcomeReview, average_grade, reviewed_summary,
)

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
    media_grade = serializers.SerializerMethodField()
    media_grades_count = serializers.SerializerMethodField()

    class Meta:
        model = GradedTradeSide
        fields = ["team", "got", "gave",
                  "received_then", "given_then", "net_then", "grade_then",
                  "received_now", "given_now", "net_now", "grade_now",
                  "estimated", "outcome", "got_their_guy", "review_note",
                  "suggested_got_their_guy", "needs_review", "outcome_player", "starters",
                  "media_grade", "media_grades_count"]

    def _review(self, obj):
        review = self.context.get("reviews", {}).get((obj.trade.trade_id, obj.team))
        return review if review is not None and review.verified else None

    def get_got_their_guy(self, obj) -> str | None:
        review = self._review(obj)
        return review.verdict if review else None

    def get_review_note(self, obj) -> str | None:
        review = self._review(obj)
        return review.note if review else None

    def _media(self, obj) -> list[str]:
        return [m.grade for m in self.context.get("media", {}).get(obj.trade.trade_id, []) if m.team == obj.team]

    def get_media_grade(self, obj) -> str | None:
        """The media's average grade for this team at the time (compare with grade_then)."""
        return average_grade(self._media(obj))

    def get_media_grades_count(self, obj) -> int:
        return len(self._media(obj))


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
    famous = serializers.SerializerMethodField()

    class Meta:
        model = GradedTrade
        fields = ["trade_id", "season", "trade_date", "teams", "verdict_then", "verdict_now",
                  "hindsight_ready", "minor", "not_graded_reason", "outcome_summary",
                  "suggested_summary", "famous", "sides"]

    def get_famous(self, obj) -> dict | None:
        f = self.context.get("famous", {}).get(obj.trade_id)
        return {"title": f.title, "source_name": f.source_name, "source_url": f.source_url} if f else None

    def get_outcome_summary(self, obj) -> str:
        reviews = [r for (tid, _), r in self.context.get("reviews", {}).items() if tid == obj.trade_id]
        return reviewed_summary(reviews, [s.team for s in obj.sides.all()])


class GradedTradeDetailSerializer(GradedTradeListSerializer):
    assets = GradedTradeAssetSerializer(many=True, read_only=True)
    media_grades = serializers.SerializerMethodField()
    sources = serializers.SerializerMethodField()

    class Meta(GradedTradeListSerializer.Meta):
        fields = GradedTradeListSerializer.Meta.fields + ["assets", "media_grades", "sources"]

    def get_media_grades(self, obj) -> list[dict]:
        """Verified grades only: outlet, writer, date, the grade and a link. Never article text."""
        return MediaGradeSerializer(self.context.get("media", {}).get(obj.trade_id, []), many=True).data

    def get_sources(self, obj) -> list[dict]:
        return SOURCES


class OutcomeReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = OutcomeReview
        fields = ["trade_id", "team", "verdict", "player", "qb", "note", "source_notes", "verified", "updated_at"]


class MediaGradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaGrade
        fields = ["team", "outlet", "writer", "published", "grade", "grade_printed", "url"]

