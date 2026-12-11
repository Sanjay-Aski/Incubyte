from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from events.models import Event

from .models import Booking


User = get_user_model()


class BookingApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="attendee", password="Quite strong test password 734!")
        self.other_user = User.objects.create_user(username="other", password="Quite strong test password 734!")
        self.event = Event.objects.create(
            event_code="SHOW-001",
            name="Evening Show",
            venue="Main Hall",
            category="theatre",
            starts_at=timezone.now() + timedelta(days=7),
            ticket_price=Decimal("18.50"),
            seats_available=4,
        )

    def test_booking_requires_authentication(self):
        response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(Booking.objects.count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)

    def test_invalid_ticket_counts_leave_no_booking_or_inventory_change(self):
        self.client.force_authenticate(user=self.user)

        for invalid in (0, -2, 1.5, "2", True, None):
            response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": invalid}, format="json")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(Booking.objects.count(), 0)
            self.event.refresh_from_db()
            self.assertEqual(self.event.seats_available, 4)

        missing = self.client.post(f"/api/events/{self.event.pk}/book", {}, format="json")
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_successful_booking_records_price_snapshot_and_decreases_seats(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 2}, format="json")

        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get()
        self.assertEqual(booking.user, self.user)
        self.assertEqual(booking.event, self.event)
        self.assertEqual(booking.tickets, 2)
        self.assertEqual(booking.total_price, Decimal("37.00"))
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertIsNotNone(booking.booked_at)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 2)

        self.event.ticket_price = Decimal("24.00")
        self.event.save(update_fields=["ticket_price", "updated_at"])
        booking.refresh_from_db()
        self.assertEqual(booking.total_price, Decimal("37.00"))

    def test_overbooking_and_past_event_are_rejected_without_side_effects(self):
        self.client.force_authenticate(user=self.user)
        overbooked = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 5}, format="json")
        self.assertEqual(overbooked.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

        self.event.starts_at = timezone.now() - timedelta(seconds=1)
        self.event.save(update_fields=["starts_at", "updated_at"])
        past = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json")
        self.assertEqual(past.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)

    def test_my_bookings_only_returns_current_users_records(self):
        own = Booking.objects.create(user=self.user, event=self.event, tickets=1, total_price=Decimal("18.50"))
        Booking.objects.create(user=self.other_user, event=self.event, tickets=1, total_price=Decimal("18.50"))
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/bookings/me")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [own.pk])

    def test_only_owner_can_cancel_and_cancellation_returns_seats_once(self):
        booking = Booking.objects.create(user=self.user, event=self.event, tickets=2, total_price=Decimal("37.00"))
        self.event.seats_available = 2
        self.event.save(update_fields=["seats_available", "updated_at"])

        self.client.force_authenticate(user=self.other_user)
        denied = self.client.post(f"/api/bookings/{booking.pk}/cancel")
        self.assertEqual(denied.status_code, 404)
        booking.refresh_from_db()
        self.event.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(self.event.seats_available, 2)

        self.client.force_authenticate(user=self.user)
        cancelled = self.client.post(f"/api/bookings/{booking.pk}/cancel")
        self.assertEqual(cancelled.status_code, 200)
        booking.refresh_from_db()
        self.event.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.event.seats_available, 4)

        duplicate = self.client.post(f"/api/bookings/{booking.pk}/cancel")
        self.assertEqual(duplicate.status_code, 400)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)

    def test_booking_cannot_be_cancelled_after_event_starts(self):
        booking = Booking.objects.create(user=self.user, event=self.event, tickets=1, total_price=Decimal("18.50"))
        self.event.starts_at = timezone.now() - timedelta(seconds=1)
        self.event.save(update_fields=["starts_at", "updated_at"])
        self.client.force_authenticate(user=self.user)

        response = self.client.post(f"/api/bookings/{booking.pk}/cancel")

        self.assertEqual(response.status_code, 400)
        booking.refresh_from_db()
        self.event.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(self.event.seats_available, 4)
