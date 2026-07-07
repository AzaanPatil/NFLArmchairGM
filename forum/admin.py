from django.contrib import admin

from forum.models import BuildPost, Comment, Vote


@admin.register(BuildPost)
class BuildPostAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "team", "league_year", "created_at"]
    list_filter = ["league_year"]
    search_fields = ["title"]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ["post", "author", "created_at"]


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ["post", "user", "value", "created_at"]
