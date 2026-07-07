from rest_framework import serializers

from forum.models import BuildPost, Comment


class CommentSerializer(serializers.ModelSerializer):
    author_email = serializers.CharField(source="author.email", read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "author_email", "body", "created_at"]


class BuildPostListSerializer(serializers.ModelSerializer):
    author_email = serializers.CharField(source="author.email", read_only=True)
    team_abbreviation = serializers.CharField(source="team.abbreviation", read_only=True)
    score = serializers.IntegerField(read_only=True)          # annotated in the queryset
    comment_count = serializers.IntegerField(read_only=True)   # annotated in the queryset

    class Meta:
        model = BuildPost
        fields = [
            "id", "title", "author_email", "team_abbreviation", "league_year",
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
