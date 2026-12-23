from django.contrib import admin

from .models import Question, Tag, Topic


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "done", "important", "revision_date"]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["title", "difficulty", "user", "done", "important", "revision_date"]
    list_filter = ["difficulty", "done", "important", "needs_revision"]
    search_fields = ["title"]


admin.site.register(Tag)
