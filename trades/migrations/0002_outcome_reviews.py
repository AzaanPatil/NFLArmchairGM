"""
The outcome lens becomes a suggestion; a person's OutcomeReview is the
verdict. Also creates the "Reviewers: trade grades" group for the beta.
"""

from django.db import migrations, models

REVIEWERS = "Reviewers: trade grades"


def add_group(apps, schema_editor):
    apps.get_model("auth", "Group").objects.get_or_create(name=REVIEWERS)


def remove_group(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name=REVIEWERS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("trades", "0001_initial"),
    ]

    operations = [
        migrations.RenameField("gradedtrade", "outcome_summary", "suggested_summary"),
        migrations.RenameField("gradedtradeside", "got_their_guy", "suggested_got_their_guy"),
        migrations.AddField(
            model_name="gradedtradeside",
            name="needs_review",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="OutcomeReview",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("trade_id", models.PositiveIntegerField()),
                ("team", models.CharField(max_length=3)),
                ("verdict", models.CharField(choices=[("yes", "Got their guy"), ("no", "Didn't get their guy"),
                                                      ("mixed", "Mixed")], max_length=8)),
                ("player", models.CharField(blank=True, max_length=128)),
                ("qb", models.BooleanField(default=False)),
                ("note", models.TextField(blank=True)),
                ("source_notes", models.TextField(blank=True)),
                ("verified", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["trade_id", "team"]},
        ),
        migrations.AddConstraint(
            model_name="outcomereview",
            constraint=models.UniqueConstraint(fields=("trade_id", "team"), name="unique_outcome_review"),
        ),
        migrations.RunPython(add_group, remove_group),
    ]
