from django.contrib import admin

from .models import Question, Topic


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "done", "completed_at"]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ["title", "topic", "difficulty", "user", "done"]
    list_filter = ["difficulty", "done"]
