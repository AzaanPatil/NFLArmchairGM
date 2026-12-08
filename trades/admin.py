from django.contrib import admin

from trades.models import GradedTrade, GradedTradeAsset, GradedTradeSide


class SideInline(admin.TabularInline):
    model = GradedTradeSide
    extra = 0
    fields = ["team", "got", "net_then", "grade_then", "net_now", "grade_now", "outcome"]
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
    list_display = ["trade_id", "trade_date", "teams", "verdict_then", "verdict_now", "outcome_summary"]
    list_filter = ["season", "verdict_then"]
    search_fields = ["teams", "players", "trade_id"]
    inlines = [SideInline, AssetInline]
