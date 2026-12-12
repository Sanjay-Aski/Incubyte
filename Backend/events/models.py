from django.db import models
from django.db.models.functions import Lower


class Event(models.Model):
    """A scheduled event with a price and a count of currently available seats."""
    CATEGORY_CHOICES = [
        ("concert", "Concert"),
        ("conference", "Conference"),
        ("sports", "Sports"),
        ("theatre", "Theatre"),
        ("other", "Other"),
    ]

    event_code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=180)
    venue = models.CharField(max_length=180)
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES)
    starts_at = models.DateTimeField()
    ticket_price = models.DecimalField(max_digits=10, decimal_places=2)
    seats_available = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(ticket_price__gte=0), name="event_price_nonnegative"),
            # Keep event codes unique even when their letter casing differs.
            models.UniqueConstraint(Lower("event_code"), name="event_code_case_insensitive_unique"),
        ]

    def __str__(self):
        """Show the event name and stable code in admin and logs."""
        return f"{self.name} ({self.event_code})"
