from django.db import transaction
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from events.models import Event

from .models import Booking
from .serializers import BookingSerializer, CreateBookingSerializer


class MyBookingsView(generics.ListAPIView):
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Booking.objects.filter(user=self.request.user).select_related("event")


class CreateBookingView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, event_id):
        serializer = CreateBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            try:
                event = Event.objects.select_for_update().get(pk=event_id)
            except Event.DoesNotExist:
                raise NotFound("Event not found.")
            if event.starts_at <= timezone.now():
                raise ValidationError({"event": "This event has already started."})
            tickets = serializer.validated_data["tickets"]
            if tickets > event.seats_available:
                raise ValidationError({"tickets": "There are not enough seats available."})
            event.seats_available -= tickets
            event.save(update_fields=["seats_available", "updated_at"])
            booking = Booking.objects.create(
                user=request.user,
                event=event,
                tickets=tickets,
                total_price=event.ticket_price * tickets,
            )
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)


class CancelBookingView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, booking_id):
        with transaction.atomic():
            try:
                booking = Booking.objects.select_for_update().select_related("event").get(pk=booking_id)
            except Booking.DoesNotExist:
                raise NotFound("Booking not found.")
            if booking.user_id != request.user.id:
                raise NotFound("Booking not found.")
            if booking.status == Booking.Status.CANCELLED:
                raise ValidationError({"booking": "This booking is already cancelled."})
            event = Event.objects.select_for_update().get(pk=booking.event_id)
            if event.starts_at <= timezone.now():
                raise ValidationError({"booking": "A booking cannot be cancelled after the event starts."})
            booking.status = Booking.Status.CANCELLED
            booking.save(update_fields=["status"])
            event.seats_available += booking.tickets
            event.save(update_fields=["seats_available", "updated_at"])
        return Response(BookingSerializer(booking).data)
