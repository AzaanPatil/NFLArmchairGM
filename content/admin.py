from django.contrib import admin

from content.models import Contract, ContractHistory, DraftPick, PlayerValueModelVersion, Team, Trade, Transaction


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ["abbreviation", "city", "name", "conference", "division"]
    list_filter = ["conference", "division"]
    search_fields = ["abbreviation", "city", "name"]


@admin.register(DraftPick)
class DraftPickAdmin(admin.ModelAdmin):
    list_display = ["season", "round", "pick", "team", "player_name", "position", "weighted_av"]
    list_filter = ["season", "position"]
    search_fields = ["player_name", "team"]


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ["player_name", "team", "position", "aav", "years_remaining", "signed_year"]
    list_filter = ["position"]
    search_fields = ["player_name", "team"]


@admin.register(ContractHistory)
class ContractHistoryAdmin(admin.ModelAdmin):
    list_display = ["player_name", "team", "position", "signed_year", "aav", "cap_pct"]
    list_filter = ["signed_year", "position"]
    search_fields = ["player_name", "team"]


@admin.register(Trade)
class TradeAdmin(admin.ModelAdmin):
    list_display = ["season", "trade_id", "gave_team", "received_team", "asset_type", "player_name", "pick_round", "pick_number"]
    list_filter = ["season", "asset_type", "gave_team", "received_team"]
    search_fields = ["player_name", "gave_team", "received_team"]


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ["date", "team", "player_name", "transaction_type", "position"]
    list_filter = ["transaction_type", "team"]
    search_fields = ["player_name", "team"]


@admin.register(PlayerValueModelVersion)
class PlayerValueModelVersionAdmin(admin.ModelAdmin):
    list_display = ["trained_at", "n_samples", "cv_mae", "cap_now", "is_active"]
    list_filter = ["is_active"]
