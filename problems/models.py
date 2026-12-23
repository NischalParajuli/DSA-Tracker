from django.conf import settings
from django.db import models
from django.utils import timezone


class Trackable(models.Model):
    """Shared fields for anything a user can tick off."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    done = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    def set_done(self, done):
        self.done = done
        self.completed_at = timezone.now() if done else None
        self.save(update_fields=["done", "completed_at"])


class Topic(Trackable):
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_topic_per_user"),
        ]

    def __str__(self):
        return self.name


class Question(Trackable):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    topic = models.ForeignKey(
        Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name="questions"
    )
    title = models.CharField(max_length=200)
    url = models.URLField("Link", blank=True)
    difficulty = models.CharField(
        max_length=6, choices=Difficulty.choices, default=Difficulty.EASY
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["done", "-created_at", "-pk"]

    def __str__(self):
        return self.title
