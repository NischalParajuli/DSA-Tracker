from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Trackable(models.Model):
    """Shared fields for anything a user can tick off."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    done = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    important = models.BooleanField(default=False)
    needs_revision = models.BooleanField("Marked for revision", default=False)
    revision_date = models.DateField(null=True, blank=True)

    class Meta:
        abstract = True

    def set_done(self, done):
        self.done = done
        self.completed_at = timezone.now() if done else None
        self.save(update_fields=["done", "completed_at"])

    @property
    def revision_due(self):
        return bool(self.revision_date and self.revision_date <= timezone.localdate())

    def set_flag(self, field, value):
        """Turn "important" or "needs_revision" on or off."""
        setattr(self, field, value)
        if field == "needs_revision" and not value:
            self.revision_date = None
        self.save(update_fields=[field, "revision_date"])


class Topic(Trackable):
    name = models.CharField(max_length=100)
    description = models.TextField("Description and learning material", blank=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_topic_per_user"),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("topic_detail", args=[self.pk])


class Tag(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=30)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_tag_per_user"),
        ]

    def __str__(self):
        return self.name


class Question(Trackable):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    topics = models.ManyToManyField(Topic, blank=True, related_name="questions")
    tags = models.ManyToManyField(Tag, blank=True, related_name="questions")
    title = models.CharField(max_length=200)
    url = models.URLField("Link", blank=True)
    difficulty = models.CharField(
        max_length=6, choices=Difficulty.choices, default=Difficulty.EASY
    )
    notes = models.TextField(blank=True)
    answer = models.TextField("Your answer", blank=True)

    class Meta:
        ordering = ["done", "-created_at", "-pk"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("question_detail", args=[self.pk])

    def set_tags(self, names):
        tags = [Tag.objects.get_or_create(user=self.user, name=name)[0] for name in names]
        self.tags.set(tags)


def clean_tag_names(names):
    """Lower-case, trim and de-duplicate, keeping the given order."""
    return list(dict.fromkeys(n.strip().lower() for n in names if n.strip()))
