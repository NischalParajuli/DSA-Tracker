from django.db import migrations

FIELDS = ["done", "completed_at", "important", "needs_revision", "revision_date", "review_count"]


def share_topics(apps, schema_editor):
    """Keep one topic per name and move each owner's marks to TopicProgress."""
    Topic = apps.get_model("problems", "Topic")
    TopicProgress = apps.get_model("problems", "TopicProgress")
    kept = {}
    # Staff topics first, so their wording is the one that stays.
    for topic in Topic.objects.order_by("-user__is_staff", "created_at", "pk"):
        shared = kept.setdefault(topic.name.lower(), topic)
        marks = {name: getattr(topic, name) for name in FIELDS}
        if marks["done"] or marks["important"] or marks["needs_revision"]:
            TopicProgress.objects.get_or_create(
                user_id=topic.user_id, topic=shared, defaults=marks
            )
        if shared.pk == topic.pk:
            continue
        for question in topic.questions.all():
            question.topics.add(shared)
        if topic.description and topic.description not in shared.description:
            shared.description = "\n\n".join(filter(None, [shared.description, topic.description]))
            shared.save(update_fields=["description"])
        topic.delete()


class Migration(migrations.Migration):
    dependencies = [("problems", "0007_topic_progress")]

    operations = [migrations.RunPython(share_topics)]
