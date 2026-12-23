from django.utils import timezone
from rest_framework import serializers

from .models import Question, Topic


class TrackableSerializer(serializers.ModelSerializer):
    """Keeps completed_at in step with done."""

    def validate(self, attrs):
        was_done = bool(self.instance and self.instance.done)
        done = attrs.get("done", was_done)
        if done != was_done:
            attrs["completed_at"] = timezone.now() if done else None
        return attrs


class TopicSerializer(TrackableSerializer):
    class Meta:
        model = Topic
        fields = ["id", "name", "done", "completed_at", "created_at"]
        read_only_fields = ["completed_at", "created_at"]

    def validate_name(self, name):
        others = Topic.objects.filter(user=self.context["request"].user, name__iexact=name)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError("You already have this topic.")
        return name


class OwnTopicField(serializers.PrimaryKeyRelatedField):
    """Accepts only the current user's topics."""

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return Topic.objects.none()
        return Topic.objects.filter(user=request.user)


class QuestionSerializer(TrackableSerializer):
    topic = OwnTopicField(required=False, allow_null=True)

    class Meta:
        model = Question
        fields = [
            "id", "title", "topic", "difficulty", "url", "notes",
            "done", "completed_at", "created_at",
        ]
        read_only_fields = ["completed_at", "created_at"]
