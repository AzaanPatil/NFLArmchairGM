"""
forum/services.py — publishing is almost entirely a presentation layer
over Phases 3-5's existing data, per the plan: freeze whatever
rosters.UserRosterBuildDetailSerializer and rosters.depth_chart already
compute, no new domain logic of its own.
"""

from __future__ import annotations

from dataclasses import asdict

from forum.models import BuildPost
from rosters.depth_chart import team_weaknesses
from rosters.models import UserRosterBuild
from rosters.serializers import UserRosterBuildDetailSerializer


def snapshot_build(build: UserRosterBuild) -> dict:
    detail = UserRosterBuildDetailSerializer(build).data
    weaknesses = [asdict(g) for g in team_weaknesses(build, top_n=5)]
    return {**detail, "weaknesses": weaknesses}


def publish_build(user, build: UserRosterBuild, title: str) -> BuildPost:
    return BuildPost.objects.create(
        author=user, source_build=build, team=build.team, league_year=build.league_year,
        title=title or f"My {build.team.name} Build", snapshot=snapshot_build(build),
    )
