from django.db import migrations


def copy_topics(apps, schema_editor):
    Question = apps.get_model("problems", "Question")
    for question in Question.objects.filter(topic__isnull=False):
        question.topics.add(question.topic_id)


class Migration(migrations.Migration):
    dependencies = [("problems", "0002_add_topics")]

    operations = [migrations.RunPython(copy_topics, migrations.RunPython.noop)]
