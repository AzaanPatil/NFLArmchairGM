from rest_framework import serializers

from forum.models import BuildPost, Comment

# The forum is public (Guests read it), so authors are shown by display
# name only. It used to send author_email, which exposed every poster's
# email address (fixed in Phase 13.3).


class AuthorFields(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.public_name", read_only=True)
    author_badges = serializers.SerializerMethodField()

    def get_author_badges(self, obj):
        from pickem.services import badges_for
        return badges_for([obj.author_id]).get(obj.author_id, [])


class CommentSerializer(AuthorFields):
    class Meta:
        model = Comment
        fields = ["id", "author_name", "author_badges", "body", "created_at"]


class BuildPostListSerializer(AuthorFields):
    team_abbreviation = serializers.CharField(source="team.abbreviation", read_only=True)
    score = serializers.IntegerField(read_only=True)          # annotated in the queryset
    comment_count = serializers.IntegerField(read_only=True)   # annotated in the queryset

    class Meta:
        model = BuildPost
        fields = [
            "id", "title", "author_name", "author_badges", "team_abbreviation", "league_year",
            "score", "comment_count", "is_hidden", "created_at",
        ]


class BuildPostDetailSerializer(BuildPostListSerializer):
    snapshot = serializers.JSONField(read_only=True)
    comments = CommentSerializer(many=True, read_only=True)
    my_vote = serializers.SerializerMethodField()

    class Meta(BuildPostListSerializer.Meta):
        fields = BuildPostListSerializer.Meta.fields + ["snapshot", "comments", "my_vote"]

    def get_my_vote(self, obj: BuildPost):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        v = obj.votes.filter(user=request.user).first()
        return v.value if v else None
