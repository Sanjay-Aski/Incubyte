import hashlib
import hmac
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from events.models import Event

from .models import Booking, PaymentAttempt


User = get_user_model()
RAZORPAY_KEY_ID = "rzp_test_example"
RAZORPAY_KEY_SECRET = "test_secret_for_signatures"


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
        self.assertEqual(PaymentAttempt.objects.count(), 0)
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

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_payment_order_reserves_seats_and_confirmed_booking_waits_for_verified_payment(self):
        self.client.force_authenticate(user=self.user)
        payment_id = "pay_test_001"
        order_id = "order_test_001"

        def razorpay_response(path, method="GET", payload=None):
            if path == "/orders":
                return {"id": order_id}
            if path == f"/payments/{payment_id}":
                return {
                    "id": payment_id,
                    "order_id": order_id,
                    "amount": 3700,
                    "currency": "INR",
                    "status": "captured",
                }
            self.fail(f"Unexpected Razorpay request: {method} {path}")

        with patch("bookings.views.razorpay_request", side_effect=razorpay_response) as gateway:
            order_response = self.client.post(
                f"/api/events/{self.event.pk}/book",
                {"tickets": 2, "total_price": "0.01", "amount": 1},
                format="json",
            )

            self.assertEqual(order_response.status_code, 201)
            self.assertEqual(order_response.data["order_id"], order_id)
            self.assertEqual(order_response.data["amount"], 3700)
            self.assertEqual(order_response.data["currency"], "INR")
            self.assertEqual(Booking.objects.count(), 0)
            attempt = PaymentAttempt.objects.get(order_id=order_id)
            self.assertEqual(attempt.total_price, Decimal("37.00"))
            self.assertEqual(attempt.status, PaymentAttempt.Status.PENDING)
            self.event.refresh_from_db()
            self.assertEqual(self.event.seats_available, 2)

            self.event.ticket_price = Decimal("24.00")
            self.event.save(update_fields=["ticket_price", "updated_at"])
            signature = hmac.new(
                RAZORPAY_KEY_SECRET.encode("utf-8"),
                f"{order_id}|{payment_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            callback = {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            }
            verified = self.client.post("/api/payments/verify", callback, format="json")

            self.assertEqual(verified.status_code, 201)
            self.assertTrue(verified.data["booking_created"])
            booking = Booking.objects.get()
            self.assertEqual(booking.user, self.user)
            self.assertEqual(booking.event, self.event)
            self.assertEqual(booking.tickets, 2)
            self.assertEqual(booking.total_price, Decimal("37.00"))
            self.assertEqual(booking.status, Booking.Status.CONFIRMED)
            self.assertIsNotNone(booking.booked_at)
            self.event.refresh_from_db()
            self.assertEqual(self.event.seats_available, 2)

            duplicate = self.client.post("/api/payments/verify", callback, format="json")
            self.assertEqual(duplicate.status_code, 200)
            self.assertFalse(duplicate.data["booking_created"])
            self.assertEqual(Booking.objects.count(), 1)
            self.event.refresh_from_db()
            self.assertEqual(self.event.seats_available, 2)
            self.assertEqual(gateway.call_count, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_invalid_payment_signature_does_not_confirm_booking_or_release_reserved_seats(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_bad_signature"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            response = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(response.status_code, 201)

        rejected = self.client.post("/api/payments/verify", {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": "pay_test_invalid",
            "razorpay_signature": "not-a-valid-signature",
        }, format="json")

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(PaymentAttempt.objects.get(order_id=order_id).status, PaymentAttempt.Status.PENDING)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_payment_with_wrong_amount_does_not_create_booking(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_mismatch"
        payment_id = "pay_test_mismatch"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)
        signature = hmac.new(
            RAZORPAY_KEY_SECRET.encode("utf-8"),
            f"{order_id}|{payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        payment_details = {
            "id": payment_id,
            "order_id": order_id,
            "amount": 1800,  # The order is for 1850 paise.
            "currency": "INR",
            "status": "captured",
        }
        with patch("bookings.views.razorpay_request", return_value=payment_details):
            rejected = self.client.post("/api/payments/verify", {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            }, format="json")

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_uncaptured_payment_does_not_create_booking(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_uncaptured"
        payment_id = "pay_test_uncaptured"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)
        signature = hmac.new(
            RAZORPAY_KEY_SECRET.encode("utf-8"),
            f"{order_id}|{payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        payment_details = {
            "id": payment_id,
            "order_id": order_id,
            "amount": 1850,
            "currency": "INR",
            "status": "created",
        }
        with patch("bookings.views.razorpay_request", return_value=payment_details):
            rejected = self.client.post("/api/payments/verify", {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            }, format="json")

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(PaymentAttempt.objects.get(order_id=order_id).status, PaymentAttempt.Status.PENDING)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_authorized_payment_is_captured_before_booking_is_confirmed(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_capture"
        payment_id = "pay_test_capture"
        authorized = {
            "id": payment_id,
            "order_id": order_id,
            "amount": 1850,
            "currency": "INR",
            "status": "authorized",
        }
        captured = {**authorized, "status": "captured"}

        def razorpay_response(path, method="GET", payload=None):
            if path == "/orders":
                return {"id": order_id}
            if path == f"/payments/{payment_id}" and method == "GET":
                return authorized
            if path == f"/payments/{payment_id}/capture" and method == "POST":
                self.assertEqual(payload, {"amount": 1850, "currency": "INR"})
                return captured
            self.fail(f"Unexpected Razorpay request: {method} {path}")

        signature = hmac.new(
            RAZORPAY_KEY_SECRET.encode("utf-8"),
            f"{order_id}|{payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        with patch("bookings.views.razorpay_request", side_effect=razorpay_response):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
            self.assertEqual(created.status_code, 201)
            verified = self.client.post("/api/payments/verify", {
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": signature,
            }, format="json")

        self.assertEqual(verified.status_code, 201)
        self.assertEqual(Booking.objects.get().status, Booking.Status.CONFIRMED)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_captured_payment_can_be_recovered_if_checkout_callback_was_lost(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_recovery"
        payment_id = "pay_test_recovery"
        payment_details = {
            "id": payment_id,
            "order_id": order_id,
            "amount": 1850,
            "currency": "INR",
            "status": "captured",
        }
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)

        with (
            patch("bookings.views.order_payments", return_value=[payment_details]),
            patch("bookings.views.razorpay_request", return_value=payment_details),
        ):
            recovered = self.client.post(
                "/api/payments/verify", {"razorpay_order_id": order_id}, format="json"
            )

        self.assertEqual(recovered.status_code, 201)
        self.assertTrue(recovered.data["booking_created"])
        self.assertEqual(Booking.objects.get().total_price, Decimal("18.50"))

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_only_payment_order_owner_can_verify_or_cancel_checkout(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_owner"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(user=self.other_user)
        with patch("bookings.views.razorpay_request") as gateway, patch("bookings.views.order_payments") as payments:
            verify = self.client.post(
                "/api/payments/verify", {"razorpay_order_id": order_id}, format="json"
            )
            cancel = self.client.post(
                "/api/payments/cancel", {"razorpay_order_id": order_id}, format="json"
            )

        self.assertEqual(verify.status_code, 404)
        self.assertEqual(cancel.status_code, 404)
        gateway.assert_not_called()
        payments.assert_not_called()
        self.assertEqual(Booking.objects.count(), 0)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_expired_attempt_with_only_failed_payments_releases_seats_once(self):
        self.client.force_authenticate(user=self.user)
        old_order_id = "order_test_expired"
        with patch("bookings.views.razorpay_request", return_value={"id": old_order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)
        old_attempt = PaymentAttempt.objects.get(order_id=old_order_id)
        old_attempt.expires_at = timezone.now() - timedelta(minutes=1)
        old_attempt.save(update_fields=["expires_at"])

        with (
            patch("bookings.views.order_payments", return_value=[{"status": "failed"}]),
            patch("bookings.views.razorpay_request", return_value={"id": "order_test_new"}),
        ):
            replacement = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )

        self.assertEqual(replacement.status_code, 201)
        old_attempt.refresh_from_db()
        self.assertEqual(old_attempt.status, PaymentAttempt.Status.EXPIRED)
        self.assertEqual(PaymentAttempt.objects.get(order_id="order_test_new").status, PaymentAttempt.Status.PENDING)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_cancelling_checkout_releases_seats_only_when_no_payment_is_active(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_cancel"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 2}, format="json"
            )
        self.assertEqual(created.status_code, 201)

        with patch("bookings.views.order_payments", return_value=[]):
            cancelled = self.client.post(
                "/api/payments/cancel", {"razorpay_order_id": order_id}, format="json"
            )

        self.assertEqual(cancelled.status_code, 200)
        self.assertTrue(cancelled.data["released"])
        self.assertEqual(PaymentAttempt.objects.get(order_id=order_id).status, PaymentAttempt.Status.FAILED)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)
        self.assertEqual(Booking.objects.count(), 0)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_checkout_cannot_release_seats_while_payment_is_active(self):
        self.client.force_authenticate(user=self.user)
        order_id = "order_test_active"
        with patch("bookings.views.razorpay_request", return_value={"id": order_id}):
            created = self.client.post(
                f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json"
            )
        self.assertEqual(created.status_code, 201)

        with patch("bookings.views.order_payments", return_value=[{"status": "authorized"}]):
            rejected = self.client.post(
                "/api/payments/cancel", {"razorpay_order_id": order_id}, format="json"
            )

        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(PaymentAttempt.objects.get(order_id=order_id).status, PaymentAttempt.Status.PENDING)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    @override_settings(RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET="")
    def test_unconfigured_gateway_releases_seat_reservation_and_creates_no_booking(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(PaymentAttempt.objects.get().status, PaymentAttempt.Status.FAILED)
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)

    @override_settings(RAZORPAY_KEY_ID=RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET=RAZORPAY_KEY_SECRET)
    def test_free_event_books_without_calling_payment_gateway(self):
        self.client.force_authenticate(user=self.user)
        self.event.ticket_price = Decimal("0.00")
        self.event.save(update_fields=["ticket_price", "updated_at"])

        with patch("bookings.views.razorpay_request") as gateway:
            response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Booking.objects.get().total_price, Decimal("0.00"))
        self.assertEqual(PaymentAttempt.objects.count(), 0)
        gateway.assert_not_called()
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 3)

    def test_paid_checkout_amount_below_razorpays_minimum_is_rejected_without_reserving_seats(self):
        self.client.force_authenticate(user=self.user)
        self.event.ticket_price = Decimal("0.50")
        self.event.save(update_fields=["ticket_price", "updated_at"])

        with patch("bookings.views.razorpay_request") as gateway:
            response = self.client.post(f"/api/events/{self.event.pk}/book", {"tickets": 1}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(PaymentAttempt.objects.count(), 0)
        gateway.assert_not_called()
        self.event.refresh_from_db()
        self.assertEqual(self.event.seats_available, 4)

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
