from django.contrib import admin

from trades.models import GradedTrade, GradedTradeAsset, GradedTradeSide, OutcomeReview


class SideInline(admin.TabularInline):
    model = GradedTradeSide
    extra = 0
    fields = ["team", "got", "net_then", "grade_then", "net_now", "grade_now", "outcome",
              "suggested_got_their_guy", "needs_review"]
    readonly_fields = fields
    can_delete = False


class AssetInline(admin.TabularInline):
    model = GradedTradeAsset
    extra = 0
    fields = ["gave", "received", "label", "value_then", "then_basis", "value_now", "now_basis"]
    readonly_fields = fields
    can_delete = False


@admin.register(GradedTrade)
class GradedTradeAdmin(admin.ModelAdmin):
    list_display = ["trade_id", "trade_date", "teams", "verdict_then", "verdict_now", "suggested_summary"]
    list_filter = ["season", "verdict_then", "sides__needs_review"]
    search_fields = ["teams", "players", "trade_id"]
    inlines = [SideInline, AssetInline]


@admin.register(OutcomeReview)
class OutcomeReviewAdmin(admin.ModelAdmin):
    """The "Did they get their guy?" calls fans see. Add new ones here or in the CSV."""
    list_display = ["trade_id", "team", "verdict", "player", "note", "verified", "updated_at"]
    list_filter = ["verdict", "verified"]
    search_fields = ["trade_id", "team", "player"]
