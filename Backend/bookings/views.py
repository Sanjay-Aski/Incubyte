"""Booking endpoints and the seat reservation lifecycle for online payments."""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from events.models import Event

from .models import Booking, PaymentAttempt
from .serializers import BookingSerializer, CreateBookingSerializer


RAZORPAY_API_URL = "https://api.razorpay.com/v1"
PAYMENT_HOLD_DURATION = timedelta(minutes=15)


class PaymentGatewayError(APIException):
    """Represent a failed or invalid response from Razorpay."""
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The payment provider could not complete the request. Please try again."
    default_code = "payment_gateway_error"


class PaymentConfigurationError(APIException):
    """Report missing payment credentials as a service configuration error."""
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Online payments are not configured. Add Razorpay test keys to the backend environment."
    default_code = "payment_not_configured"


def razorpay_request(path, method="GET", payload=None):
    """Make an authenticated Razorpay API request and normalize gateway errors."""
    key_id = getattr(settings, "RAZORPAY_KEY_ID", "")
    key_secret = getattr(settings, "RAZORPAY_KEY_SECRET", "")
    if not key_id or not key_secret:
        raise PaymentConfigurationError()

    credentials = f"{key_id}:{key_secret}".encode("utf-8")
    headers = {"Authorization": f"Basic {base64.b64encode(credentials).decode('ascii')}"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(f"{RAZORPAY_API_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            details = json.loads(error.read().decode("utf-8"))
            message = details.get("error", {}).get("description")
        except (ValueError, AttributeError):
            message = None
        raise PaymentGatewayError(message or "Razorpay rejected the payment request.") from error
    except (URLError, TimeoutError, ValueError) as error:
        raise PaymentGatewayError() from error


def order_payments(order_id):
    """Return the payments currently associated with a Razorpay order."""
    result = razorpay_request(f"/orders/{order_id}/payments")
    return result.get("items", []) if isinstance(result, dict) else []


def release_payment_attempt(attempt_id, final_status):
    """Settle a pending attempt and return its reserved seats exactly once."""
    attempt = PaymentAttempt.objects.filter(pk=attempt_id).only("event_id", "order_id").first()
    if not attempt:
        return False
    with transaction.atomic():
        event = Event.objects.select_for_update().get(pk=attempt.event_id)
        attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        if attempt.status != PaymentAttempt.Status.PENDING:
            return False
        attempt.status = final_status
        attempt.save(update_fields=["status"])
        event.seats_available += attempt.tickets
        event.save(update_fields=["seats_available", "updated_at"])
        return True


def expire_stale_payment_attempts(event_id):
    """Check expired holds with Razorpay before making their seats bookable again."""
    stale = PaymentAttempt.objects.filter(
        event_id=event_id, status=PaymentAttempt.Status.PENDING, expires_at__lte=timezone.now()
    ).values_list("id", "order_id")
    for attempt_id, order_id in stale.iterator():
        if order_id:
            try:
                payments = order_payments(order_id)
            except (PaymentGatewayError, PaymentConfigurationError):
                continue
            # Checkout is closed by the client after the hold duration. Keep a
            # stale reservation if Razorpay reports a payment still in progress.
            if any(payment.get("status") != "failed" for payment in payments):
                continue
        release_payment_attempt(attempt_id, PaymentAttempt.Status.EXPIRED)


def payment_callback_response(booking, created):
    """Serialize a booking and indicate whether this request created it."""
    response = BookingSerializer(booking).data
    response["booking_created"] = created
    return response


class MyBookingsView(generics.ListAPIView):
    """List only the bookings owned by the signed-in user."""
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Fetch the current user's bookings with event details in one query."""
        return Booking.objects.filter(user=self.request.user).select_related("event")


class SalesAnalyticsView(APIView):
    """Provide staff with confirmed sales totals and per-event performance."""
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        """Aggregate booking records for dashboard cards, trend bars, and event rows."""
        confirmed = Booking.objects.filter(status=Booking.Status.CONFIRMED)
        totals = confirmed.aggregate(
            bookings=Count("id"),
            tickets=Sum("tickets"),
            revenue=Sum("total_price"),
        )
        revenue = totals["revenue"] or Decimal("0.00")
        booking_count = totals["bookings"] or 0

        current_month = timezone.localdate().replace(day=1)
        month_labels = []
        for offset in reversed(range(6)):
            month_number = current_month.year * 12 + current_month.month - 1 - offset
            year, month_index = divmod(month_number, 12)
            month = date(year, month_index + 1, 1)
            month_labels.append({"month": month.strftime("%Y-%m"), "revenue": Decimal("0.00"), "tickets": 0})

        first_month = date.fromisoformat(month_labels[0]["month"] + "-01")
        sales_start = timezone.make_aware(datetime.combine(first_month, datetime.min.time()))
        sales_by_month = confirmed.filter(booked_at__gte=sales_start).annotate(
            month=TruncMonth("booked_at")
        ).values("month").annotate(
            revenue=Sum("total_price"), tickets=Sum("tickets")
        )
        monthly_by_key = {item["month"].strftime("%Y-%m"): item for item in sales_by_month}
        monthly_sales = []
        for month in month_labels:
            item = monthly_by_key.get(month["month"], {})
            monthly_sales.append({
                "month": month["month"],
                "revenue": str(item.get("revenue") or Decimal("0.00")),
                "tickets": item.get("tickets") or 0,
            })

        events = Event.objects.annotate(
            bookings_count=Count("bookings", filter=Q(bookings__status=Booking.Status.CONFIRMED)),
            tickets_sold=Sum("bookings__tickets", filter=Q(bookings__status=Booking.Status.CONFIRMED)),
            revenue=Sum("bookings__total_price", filter=Q(bookings__status=Booking.Status.CONFIRMED)),
        ).order_by("-revenue", "starts_at", "id")

        return Response({
            "summary": {
                "confirmed_bookings": booking_count,
                "cancelled_bookings": Booking.objects.filter(status=Booking.Status.CANCELLED).count(),
                "tickets_sold": totals["tickets"] or 0,
                "gross_revenue": str(revenue),
                "average_order_value": str((revenue / booking_count).quantize(Decimal("0.01"))) if booking_count else "0.00",
                "upcoming_events": Event.objects.filter(starts_at__gt=timezone.now()).count(),
            },
            "monthly_sales": monthly_sales,
            "events": [{
                "id": event.id,
                "name": event.name,
                "category": event.category,
                "starts_at": event.starts_at,
                "seats_available": event.seats_available,
                "confirmed_bookings": event.bookings_count,
                "tickets_sold": event.tickets_sold or 0,
                "revenue": str(event.revenue or Decimal("0.00")),
            } for event in events],
        })


class CreateBookingView(APIView):
    """Reserve seats and create either a free booking or a Razorpay order."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, event_id):
        """Validate availability and reserve seats before contacting the gateway."""
        serializer = CreateBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        expire_stale_payment_attempts(event_id)
        tickets = serializer.validated_data["tickets"]
        # Lock the event while checking inventory and recording the hold so two
        # simultaneous requests cannot reserve the same seats.
        with transaction.atomic():
            try:
                event = Event.objects.select_for_update().get(pk=event_id)
            except Event.DoesNotExist:
                raise NotFound("Event not found.")
            if event.starts_at <= timezone.now():
                raise ValidationError({"event": "This event has already started."})
            if tickets > event.seats_available:
                raise ValidationError({"tickets": "There are not enough seats available."})
            total_price = event.ticket_price * tickets
            amount_paise = int((total_price * Decimal("100")).quantize(Decimal("1")))
            if 0 < amount_paise < 100:
                raise ValidationError({"tickets": "Razorpay requires a payment total of at least ₹1.00."})
            event.seats_available -= tickets
            event.save(update_fields=["seats_available", "updated_at"])
            if total_price == 0:
                booking = Booking.objects.create(
                    user=request.user,
                    event=event,
                    tickets=tickets,
                    total_price=total_price,
                )
                return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)
            attempt = PaymentAttempt.objects.create(
                user=request.user,
                event=event,
                tickets=tickets,
                total_price=total_price,
                receipt=uuid.uuid4().hex,
                expires_at=timezone.now() + PAYMENT_HOLD_DURATION,
            )
        # Keep network I/O outside the database transaction; release the hold if
        # order creation fails so unavailable gateway calls do not strand seats.
        try:
            order = razorpay_request("/orders", method="POST", payload={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": attempt.receipt,
                "notes": {"event_id": str(event.pk), "user_id": str(request.user.pk)},
            })
            if not isinstance(order, dict):
                raise PaymentGatewayError("Razorpay returned an invalid order response.")
            order_id = order.get("id")
            if not order_id:
                raise PaymentGatewayError("Razorpay did not return an order ID.")
            attempt.order_id = order_id
            attempt.save(update_fields=["order_id"])
        except (PaymentGatewayError, APIException):
            release_payment_attempt(attempt.pk, PaymentAttempt.Status.FAILED)
            raise
        return Response({
            "key_id": settings.RAZORPAY_KEY_ID,
            "order_id": order_id,
            "amount": amount_paise,
            "currency": "INR",
            "event_name": event.name,
            "tickets": tickets,
            "attempt_expires_at": attempt.expires_at,
        }, status=status.HTTP_201_CREATED)


class VerifyPaymentView(APIView):
    """Verify a captured payment and convert its seat hold into a booking."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Check ownership, signature, order details, and capture status before booking."""
        order_id = request.data.get("razorpay_order_id")
        payment_id = request.data.get("razorpay_payment_id")
        signature = request.data.get("razorpay_signature")
        if not isinstance(order_id, str) or not order_id:
            raise ValidationError({"payment": "A Razorpay order ID is required."})

        attempt = PaymentAttempt.objects.filter(order_id=order_id, user=request.user).first()
        if not attempt:
            raise NotFound("Payment order not found.")
        if payment_id:
            # Verify Razorpay's HMAC before trusting any payment ID from the client.
            if not isinstance(payment_id, str) or not isinstance(signature, str) or not signature:
                raise ValidationError({"payment": "Razorpay payment details are incomplete."})
            key_secret = getattr(settings, "RAZORPAY_KEY_SECRET", "")
            expected_signature = hmac.new(
                key_secret.encode("utf-8"),
                f"{attempt.order_id}|{payment_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if not key_secret or not hmac.compare_digest(expected_signature, signature):
                raise ValidationError({"payment": "Payment signature is invalid."})
        else:
            # Recovery path for a captured payment when checkout closed before
            # the browser could deliver its signed callback.
            captured = next(
                (item for item in order_payments(attempt.order_id) if item.get("status") == "captured"),
                None,
            )
            payment_id = captured.get("id") if captured else None
            if not payment_id:
                raise ValidationError({"payment": "Razorpay has not confirmed a captured payment for this order."})

        payment = razorpay_request(f"/payments/{payment_id}")
        expected_paise = int((attempt.total_price * Decimal("100")).quantize(Decimal("1")))
        if not isinstance(payment, dict):
            raise PaymentGatewayError("Razorpay returned an invalid payment response.")
        if (
            payment.get("order_id") != attempt.order_id
            or payment.get("amount") != expected_paise
            or payment.get("currency") != "INR"
        ):
            raise ValidationError({"payment": "The payment details do not match this ticket order."})
        if payment.get("status") == "authorized":
            payment = razorpay_request(
                f"/payments/{payment_id}/capture",
                method="POST",
                payload={"amount": expected_paise, "currency": "INR"},
            )
        if (
            not isinstance(payment, dict)
            or payment.get("order_id") != attempt.order_id
            or payment.get("amount") != expected_paise
            or payment.get("currency") != "INR"
            or payment.get("status") != "captured"
        ):
            raise ValidationError({"payment": "Razorpay has not confirmed a captured payment for this order."})

        # Serialize concurrent callbacks and make repeated valid callbacks idempotent.
        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=attempt.event_id)
            attempt = PaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
            if attempt.status == PaymentAttempt.Status.PAID:
                if attempt.payment_id != payment_id:
                    raise ValidationError({"payment": "This order was already completed with another payment."})
                return Response(payment_callback_response(attempt.booking, created=False))
            if attempt.status != PaymentAttempt.Status.PENDING:
                raise ValidationError({"payment": "This payment reservation is no longer active. Please contact support."})
            booking = Booking.objects.create(
                user=request.user,
                event=event,
                tickets=attempt.tickets,
                total_price=attempt.total_price,
            )
            attempt.status = PaymentAttempt.Status.PAID
            attempt.payment_id = payment_id
            attempt.booking = booking
            attempt.save(update_fields=["status", "payment_id", "booking"])
        return Response(payment_callback_response(booking, created=True), status=status.HTTP_201_CREATED)


class CancelPaymentAttemptView(APIView):
    """Release checkout seats only after the gateway reports no active payment."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Cancel a pending checkout while preserving holds for in-flight payments."""
        order_id = request.data.get("razorpay_order_id")
        if not isinstance(order_id, str) or not order_id:
            raise ValidationError({"payment": "A Razorpay order ID is required."})
        attempt = PaymentAttempt.objects.filter(order_id=order_id, user=request.user).first()
        if not attempt:
            raise NotFound("Payment order not found.")
        if attempt.status != PaymentAttempt.Status.PENDING:
            return Response({"released": False})
        payments = order_payments(order_id)
        if any(payment.get("status") != "failed" for payment in payments):
            raise ValidationError({"payment": "This order has a payment in progress and its seats are still reserved."})
        released = release_payment_attempt(attempt.pk, PaymentAttempt.Status.FAILED)
        return Response({"released": released})


class CancelBookingView(APIView):
    """Cancel a future booking and return its seats to the event inventory."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, booking_id):
        """Cancel only the owner's active booking before its event begins."""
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
