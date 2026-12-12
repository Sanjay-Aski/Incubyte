from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.db.models import F
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Event
from .serializers import AddSeatsSerializer, EventSerializer


class EventHasBookings(APIException):
    """Conflict returned when existing bookings protect an event from deletion."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This event has bookings and cannot be deleted."
    default_code = "event_has_bookings"


class EventListView(generics.ListCreateAPIView):
    """List upcoming events with validated filters, or create one as an admin."""
    serializer_class = EventSerializer

    def get_permissions(self):
        """Allow public reads while requiring staff access for event creation."""
        permission = permissions.IsAdminUser if self.request.method == "POST" else permissions.AllowAny
        return [permission()]

    def perform_create(self, serializer):
        """Save atomically and convert duplicate case-insensitive codes to a field error."""
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            if Event.objects.filter(event_code__iexact=serializer.validated_data.get("event_code", "")).exists():
                raise ValidationError({"event_code": "An event with this event code already exists."})
            raise

    def get_queryset(self):
        """Validate supported query parameters before applying filters to future events."""
        now = timezone.now()
        queryset = Event.objects.filter(starts_at__gt=now)
        params = self.request.query_params
        allowed_params = {"name", "venue", "category", "date_from", "date_to", "price_min", "price_max", "format"}
        unsupported = set(params.keys()) - allowed_params
        if unsupported:
            raise ValidationError({"filters": f"Unsupported filter(s): {', '.join(sorted(unsupported))}."})

        # Parse each filter once so repeated, malformed, or out-of-range values fail clearly.
        values = {}
        for param, max_length in (("name", 180), ("venue", 180), ("category", 24)):
            supplied = params.getlist(param)
            if len(supplied) > 1:
                raise ValidationError({param: "Provide this filter only once."})
            if not supplied:
                continue
            value = supplied[0].strip()
            if not value:
                continue
            if len(value) > max_length:
                raise ValidationError({param: f"Use at most {max_length} characters."})
            if param == "category":
                categories = {key for key, _label in Event.CATEGORY_CHOICES}
                value = value.lower()
                if value not in categories:
                    raise ValidationError({param: "Choose a supported event category."})
            values[param] = value

        for param in ("date_from", "date_to"):
            supplied = params.getlist(param)
            if len(supplied) > 1:
                raise ValidationError({param: "Provide this filter only once."})
            if not supplied or not supplied[0].strip():
                continue
            value = supplied[0].strip()
            try:
                parsed = date.fromisoformat(value)
                if parsed.isoformat() != value:
                    raise ValueError
            except ValueError:
                raise ValidationError({param: "Use YYYY-MM-DD format."})
            values[param] = parsed

        for param in ("price_min", "price_max"):
            supplied = params.getlist(param)
            if len(supplied) > 1:
                raise ValidationError({param: "Provide this filter only once."})
            if not supplied or not supplied[0].strip():
                continue
            raw_amount = supplied[0].strip()
            if len(raw_amount) > 32:
                raise ValidationError({param: "Enter a price with at most 2 decimal places."})
            try:
                amount = Decimal(raw_amount)
                if not amount.is_finite() or amount < 0 or amount > Decimal("99999999.99") or amount.as_tuple().exponent < -2:
                    raise InvalidOperation
            except (InvalidOperation, TypeError, ValueError):
                raise ValidationError({param: "Enter a price from 0 to 99999999.99 with at most 2 decimal places."})
            values[param] = amount

        if values.get("date_from") and values.get("date_to") and values["date_from"] > values["date_to"]:
            raise ValidationError({"date_to": "Must be the same as or later than date_from."})
        if values.get("price_min") is not None and values.get("price_max") is not None and values["price_min"] > values["price_max"]:
            raise ValidationError({"price_max": "Must be greater than or equal to price_min."})

        text_lookups = {"name": "name__icontains", "venue": "venue__icontains", "category": "category__iexact"}
        for param, lookup in text_lookups.items():
            if param in values:
                queryset = queryset.filter(**{lookup: values[param]})
        date_lookups = {"date_from": "starts_at__date__gte", "date_to": "starts_at__date__lte"}
        for param, lookup in date_lookups.items():
            if param in values:
                queryset = queryset.filter(**{lookup: values[param]})
        price_lookups = {"price_min": "ticket_price__gte", "price_max": "ticket_price__lte"}
        for param, lookup in price_lookups.items():
            if param in values:
                queryset = queryset.filter(**{lookup: values[param]})
        return queryset


class EventDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Provide staff-only event updates and deletion while protecting booked events."""
    queryset = Event.objects.all()
    serializer_class = EventSerializer
    permission_classes = [permissions.IsAdminUser]

    def perform_update(self, serializer):
        """Translate a database uniqueness race into the same validation error as normal input."""
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            code = serializer.validated_data.get("event_code", serializer.instance.event_code)
            if Event.objects.filter(event_code__iexact=code).exclude(pk=serializer.instance.pk).exists():
                raise ValidationError({"event_code": "An event with this event code already exists."})
            raise

    def perform_destroy(self, instance):
        """Map protected booking references to a clear conflict response."""
        try:
            instance.delete()
        except ProtectedError:
            raise EventHasBookings()


class AddSeatsView(APIView):
    """Increase an event's inventory without overwriting concurrent seat changes."""
    permission_classes = [permissions.IsAdminUser]

    def post(self, request, pk):
        """Add a validated number of seats using a database-side increment."""
        serializer = AddSeatsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # F() performs the increment in SQL, so parallel updates cannot lose seats.
        updated = Event.objects.filter(pk=pk).update(seats_available=F("seats_available") + serializer.validated_data["seats"])
        if not updated:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(EventSerializer(Event.objects.get(pk=pk)).data)
