import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Event",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_code", models.CharField(max_length=40, unique=True)),
                ("name", models.CharField(max_length=180)),
                ("venue", models.CharField(max_length=180)),
                ("category", models.CharField(choices=[("concert", "Concert"), ("conference", "Conference"), ("sports", "Sports"), ("theatre", "Theatre"), ("other", "Other")], max_length=24)),
                ("starts_at", models.DateTimeField()),
                ("ticket_price", models.DecimalField(decimal_places=2, max_digits=10)),
                ("seats_available", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["starts_at", "id"]},
        ),
        migrations.AddConstraint(
            model_name="event",
            constraint=models.CheckConstraint(condition=models.Q(("ticket_price__gte", 0)), name="event_price_nonnegative"),
        ),
        migrations.AddConstraint(
            model_name="event",
            constraint=models.UniqueConstraint(django.db.models.functions.text.Lower("event_code"), name="event_code_case_insensitive_unique"),
        ),
    ]
