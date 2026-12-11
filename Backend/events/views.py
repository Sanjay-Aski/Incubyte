from datetime import datetime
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
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This event has bookings and cannot be deleted."
    default_code = "event_has_bookings"


class EventListView(generics.ListCreateAPIView):
    serializer_class = EventSerializer

    def get_permissions(self):
        permission = permissions.IsAdminUser if self.request.method == "POST" else permissions.AllowAny
        return [permission()]

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            if Event.objects.filter(event_code__iexact=serializer.validated_data.get("event_code", "")).exists():
                raise ValidationError({"event_code": "An event with this event code already exists."})
            raise

    def get_queryset(self):
        now = timezone.now()
        queryset = Event.objects.filter(starts_at__gt=now)
        params = self.request.query_params
        text_filters = {"name": "name__icontains", "venue": "venue__icontains", "category": "category__iexact"}
        for param, lookup in text_filters.items():
            value = params.get(param)
            if value:
                queryset = queryset.filter(**{lookup: value.strip()})
        for param, lookup in (("date_from", "starts_at__date__gte"), ("date_to", "starts_at__date__lte")):
            value = params.get(param)
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise ValidationError({param: "Use YYYY-MM-DD format."})
                queryset = queryset.filter(**{lookup: value})
        for param, lookup in (("price_min", "ticket_price__gte"), ("price_max", "ticket_price__lte")):
            value = params.get(param)
            if value is not None:
                try:
                    amount = Decimal(value)
                    if not amount.is_finite() or amount < 0:
                        raise InvalidOperation
                except (InvalidOperation, TypeError):
                    raise ValidationError({param: "Enter a non-negative price."})
                queryset = queryset.filter(**{lookup: amount})
        return queryset


class EventDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Event.objects.all()
    serializer_class = EventSerializer
    permission_classes = [permissions.IsAdminUser]

    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            code = serializer.validated_data.get("event_code", serializer.instance.event_code)
            if Event.objects.filter(event_code__iexact=code).exclude(pk=serializer.instance.pk).exists():
                raise ValidationError({"event_code": "An event with this event code already exists."})
            raise

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise EventHasBookings()


class AddSeatsView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def post(self, request, pk):
        serializer = AddSeatsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = Event.objects.filter(pk=pk).update(seats_available=F("seats_available") + serializer.validated_data["seats"])
        if not updated:
            return Response({"detail": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(EventSerializer(Event.objects.get(pk=pk)).data)
