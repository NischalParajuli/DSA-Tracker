from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Question, Tag, Topic, TopicProgress, clean_tag_names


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


class TopicProgressSerializer(TrackableSerializer):
    class Meta:
        model = TopicProgress
        fields = [
            "done", "important", "needs_revision", "revision_date",
            "review_count", "completed_at",
        ]
        read_only_fields = ["review_count", "completed_at"]


class TopicSerializer(serializers.ModelSerializer):
    """A shared topic. "my_progress" holds the current user's marks."""

    my_progress = serializers.SerializerMethodField()

    class Meta:
        model = Topic
        fields = ["id", "name", "description", "created_at", "my_progress"]
        read_only_fields = ["created_at"]

    @extend_schema_field(TopicProgressSerializer)
    def get_my_progress(self, topic):
        return TopicProgressSerializer(topic.progress_for(self.context["request"].user)).data

    def validate_name(self, name):
        others = Topic.objects.filter(name__iexact=name)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError("This topic already exists.")
        return name


class TagNamesField(serializers.ListField):
    child = serializers.CharField(max_length=Tag._meta.get_field("name").max_length)

    def to_representation(self, tags):
        return [tag.name for tag in tags.all()]


class QuestionSerializer(TrackableSerializer):
    topics = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=Topic.objects.all()
    )
    tags = TagNamesField(required=False)

    class Meta:
        model = Question
        fields = [
            "id", "title", "topics", "tags", "difficulty", "url", "notes", "answer",
            "important", "needs_revision", "revision_date",
            "review_count", "done", "completed_at", "created_at",
        ]
        read_only_fields = ["review_count", "completed_at", "created_at"]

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
