from django.conf import settings
from django.db import models


class Booking(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="bookings")
    tickets = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    booked_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CONFIRMED)

    class Meta:
        ordering = ["-booked_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(tickets__gte=1), name="booking_tickets_positive"),
            models.CheckConstraint(condition=models.Q(total_price__gte=0), name="booking_total_nonnegative"),
        ]

    def __str__(self):
        return f"Booking {self.pk}: {self.tickets} ticket(s) for {self.event}"


class PaymentAttempt(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        EXPIRED = "expired", "Expired"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payment_attempts")
    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="payment_attempts")
    booking = models.OneToOneField(
        Booking, on_delete=models.PROTECT, related_name="payment_attempt", null=True, blank=True
    )
    receipt = models.CharField(max_length=64, unique=True)
    order_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    payment_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    tickets = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(tickets__gte=1), name="payment_tickets_positive"),
            models.CheckConstraint(condition=models.Q(total_price__gte=0), name="payment_total_nonnegative"),
        ]
