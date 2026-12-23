from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("problems", "0001_initial")]

    operations = [
        # Free up the "questions" name for the new relation.
        migrations.AlterField(
            model_name="question",
            name="topic",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=models.SET_NULL,
                related_name="+", to="problems.topic",
            ),
        ),
        migrations.AddField(
            model_name="question",
            name="topics",
            field=models.ManyToManyField(blank=True, related_name="questions", to="problems.topic"),
        ),
    ]
