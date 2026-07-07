"""
forum/views.py — Guests can browse the feed and read posts (AllowAny
GETs via IsAuthenticatedOrReadOnly); publishing, commenting, and voting
require login, matching the product's Guest/User split.
"""

from __future__ import annotations

from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from forum import services
from forum.models import BuildPost, Comment, Vote
from forum.serializers import BuildPostDetailSerializer, BuildPostListSerializer, CommentSerializer
from rosters.models import UserRosterBuild


class BuildPostViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly]
    http_method_names = ["get", "post", "delete"]

    def get_queryset(self):
        qs = BuildPost.objects.annotate(
            score=Coalesce(Sum("votes__value"), 0),
            comment_count=Count("comments", distinct=True),
        )
        # Hidden posts (Phase 7 moderation) are invisible to everyone except
        # Admins — this filters list AND detail/action endpoints uniformly,
        # since DRF's get_object() resolves through get_queryset() too.
        user = self.request.user
        if not (user.is_authenticated and user.is_staff):
            qs = qs.filter(is_hidden=False)
        team = self.request.query_params.get("team")
        if team:
            qs = qs.filter(team__abbreviation=team.upper())
        sort = self.request.query_params.get("sort", "recent")
        return qs.order_by("-score", "-created_at") if sort == "score" else qs.order_by("-created_at")

    def get_serializer_class(self):
        return BuildPostDetailSerializer if self.action == "retrieve" else BuildPostListSerializer

    def create(self, request, *args, **kwargs):
        build = UserRosterBuild.objects.filter(id=request.data.get("build_id"), user=request.user).first()
        if not build:
            return Response({"detail": "Build not found, or it isn't yours."}, status=400)
        post = services.publish_build(request.user, build, request.data.get("title", ""))
        post = self.get_queryset().get(id=post.id)   # re-fetch with score/comment_count annotations
        return Response(BuildPostDetailSerializer(post, context={"request": request}).data, status=201)

    def destroy(self, request, *args, **kwargs):
        post = self.get_object()
        if post.author_id != request.user.id:
            return Response({"detail": "You can only delete your own posts."}, status=403)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def comment(self, request, pk=None):
        post = self.get_object()
        body = (request.data.get("body") or "").strip()
        if not body:
            return Response({"detail": "Comment body is required."}, status=400)
        c = Comment.objects.create(post=post, author=request.user, body=body[:2000])
        return Response(CommentSerializer(c).data, status=201)

    @action(detail=True, methods=["post"])
    def vote(self, request, pk=None):
        """Voting the same value again toggles the vote off (Reddit-style)."""
        post = self.get_object()
        try:
            value = int(request.data.get("value"))
        except (TypeError, ValueError):
            value = None
        if value not in (1, -1):
            return Response({"detail": "value must be 1 or -1"}, status=400)

        existing = Vote.objects.filter(post=post, user=request.user).first()
        if existing and existing.value == value:
            existing.delete()
            my_vote = None
        elif existing:
            existing.value = value
            existing.save(update_fields=["value"])
            my_vote = value
        else:
            Vote.objects.create(post=post, user=request.user, value=value)
            my_vote = value

        score = post.votes.aggregate(s=Sum("value"))["s"] or 0
        return Response({"score": score, "my_vote": my_vote})
