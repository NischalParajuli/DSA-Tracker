from django.contrib import admin

from .models import Question, Tag, Topic, TopicProgress


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    search_fields = ["name"]


@admin.register(TopicProgress)
class TopicProgressAdmin(admin.ModelAdmin):
    list_display = ["topic", "user", "done", "important", "revision_date"]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["title", "difficulty", "user", "done", "important", "revision_date"]
    list_filter = ["difficulty", "done", "important", "needs_revision"]
    search_fields = ["title"]


admin.site.register(Tag)
