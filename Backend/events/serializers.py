from rest_framework import serializers

from .models import Event


class StrictPositiveIntegerField(serializers.IntegerField):
    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int):
            raise serializers.ValidationError("A whole number is required.")
        return super().to_internal_value(data)


class EventSerializer(serializers.ModelSerializer):
    seats_available = StrictPositiveIntegerField(min_value=0)

    class Meta:
        model = Event
        fields = ("id", "event_code", "name", "venue", "category", "starts_at", "ticket_price", "seats_available", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")
        extra_kwargs = {
            "event_code": {"trim_whitespace": True},
            "name": {"trim_whitespace": True},
            "venue": {"trim_whitespace": True},
            "ticket_price": {"min_value": 0},
            "seats_available": {"min_value": 0},
        }

    def validate_event_code(self, value):
        normalized = value.strip()
        duplicates = Event.objects.filter(event_code__iexact=normalized)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("An event with this event code already exists.")
        return normalized


class AddSeatsSerializer(serializers.Serializer):
    seats = StrictPositiveIntegerField(min_value=1)
