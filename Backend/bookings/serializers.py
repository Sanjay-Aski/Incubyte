from rest_framework import serializers

from .models import Booking


class StrictPositiveIntegerField(serializers.IntegerField):
    """Accept JSON integers only, rejecting booleans and numeric strings."""
    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int):
            raise serializers.ValidationError("A whole number is required.")
        return super().to_internal_value(data)


class BookingSerializer(serializers.ModelSerializer):
    """Return booking details together with read-only event summary fields."""
    event_name = serializers.CharField(source="event.name", read_only=True)
    event_starts_at = serializers.DateTimeField(source="event.starts_at", read_only=True)
    venue = serializers.CharField(source="event.venue", read_only=True)

    class Meta:
        model = Booking
        fields = ("id", "event", "event_name", "event_starts_at", "venue", "tickets", "total_price", "booked_at", "status")
        read_only_fields = fields


class CreateBookingSerializer(serializers.Serializer):
    """Validate the requested ticket count before checking event inventory."""
    tickets = StrictPositiveIntegerField(min_value=1)
