from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import Question, Tag, Topic, clean_tag_names


class TrackableSerializer(serializers.ModelSerializer):
    """Keeps completed_at and the revision fields consistent."""

    def validate(self, attrs):
        was_done = bool(self.instance and self.instance.done)
        done = attrs.get("done", was_done)
        if done != was_done:
            attrs["completed_at"] = timezone.now() if done else None
        # Same rules as the web form.
        if attrs.get("needs_revision") is False:
            attrs["revision_date"] = None
        elif attrs.get("revision_date"):
            attrs["needs_revision"] = True
        return attrs


class TopicSerializer(TrackableSerializer):
    class Meta:
        model = Topic
        fields = [
            "id", "name", "description", "important", "needs_revision", "revision_date",
            "done", "completed_at", "created_at",
        ]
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


class TagNamesField(serializers.ListField):
    child = serializers.CharField(max_length=Tag._meta.get_field("name").max_length)

    def to_representation(self, tags):
        return [tag.name for tag in tags.all()]


class QuestionSerializer(TrackableSerializer):
    topics = OwnTopicField(many=True, required=False)
    tags = TagNamesField(required=False)

    class Meta:
        model = Question
        fields = [
            "id", "title", "topics", "tags", "difficulty", "url", "notes", "answer",
            "important", "needs_revision", "revision_date",
            "done", "completed_at", "created_at",
        ]
        read_only_fields = ["completed_at", "created_at"]

    @transaction.atomic
    def create(self, validated_data):
        tags = validated_data.pop("tags", [])
        question = super().create(validated_data)
        question.set_tags(clean_tag_names(tags))
        return question

    @transaction.atomic
    def update(self, instance, validated_data):
        tags = validated_data.pop("tags", None)
        question = super().update(instance, validated_data)
        if tags is not None:
            question.set_tags(clean_tag_names(tags))
        return question
