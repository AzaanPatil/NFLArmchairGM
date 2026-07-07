from rest_framework import serializers

from rosters.models import DraftPickInventory, Player, RosterEntry, RosterMove, UserRosterBuild


class PlayerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Player
        fields = ["id", "name", "position", "real_team", "age"]


class RosterEntrySerializer(serializers.ModelSerializer):
    player = PlayerSerializer(read_only=True)
    cap_hit_this_year = serializers.SerializerMethodField()

    class Meta:
        model = RosterEntry
        fields = ["id", "player", "contract", "is_active", "cap_hit_this_year"]

    def get_cap_hit_this_year(self, obj: RosterEntry) -> float:
        from rosters.cap_adapter import contract_from_json
        build = obj.build
        c = contract_from_json(obj.contract)
        y = c.year(build.league_year)
        return y.cap_hit if y else 0.0


class DraftPickInventorySerializer(serializers.ModelSerializer):
    class Meta:
        model = DraftPickInventory
        fields = ["id", "year", "round", "original_team", "current_team", "approx_overall_pick", "is_traded_away"]


class RosterMoveSerializer(serializers.ModelSerializer):
    class Meta:
        model = RosterMove
        fields = ["id", "sequence", "move_type", "summary", "detail", "created_at"]


class UserRosterBuildSerializer(serializers.ModelSerializer):
    team_abbreviation = serializers.CharField(source="team.abbreviation", read_only=True)

    class Meta:
        model = UserRosterBuild
        fields = ["id", "team", "team_abbreviation", "league_year", "label", "created_at", "updated_at"]
        extra_kwargs = {"team": {"write_only": True}}


class UserRosterBuildDetailSerializer(UserRosterBuildSerializer):
    roster = serializers.SerializerMethodField()
    pick_inventory = DraftPickInventorySerializer(many=True, read_only=True)
    moves = RosterMoveSerializer(many=True, read_only=True)
    cap_sheet = serializers.SerializerMethodField()

    class Meta(UserRosterBuildSerializer.Meta):
        fields = UserRosterBuildSerializer.Meta.fields + ["roster", "pick_inventory", "moves", "cap_sheet"]

    def get_roster(self, obj: UserRosterBuild):
        return RosterEntrySerializer(obj.roster_entries.filter(is_active=True), many=True).data

    def get_cap_sheet(self, obj: UserRosterBuild) -> dict:
        from rosters.services import build_cap_sheet
        sheet = build_cap_sheet(obj)
        return {
            "league_cap": sheet.league_cap,
            "top51_number": sheet.top51_number(),
            "full_roster_number": sheet.full_roster_number(),
            "dead_money_total": sheet.dead_money_total,
            "cap_space_offseason": sheet.cap_space(offseason=True),
            "cap_space_in_season": sheet.cap_space(offseason=False),
        }
