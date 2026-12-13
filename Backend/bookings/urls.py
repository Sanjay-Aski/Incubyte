from django.urls import path

from .views import CancelBookingView, CancelPaymentAttemptView, CreateBookingView, MyBookingsView, SalesAnalyticsView, VerifyPaymentView

urlpatterns = [
    path("bookings/me", MyBookingsView.as_view(), name="my-bookings"),
    path("analytics/sales", SalesAnalyticsView.as_view(), name="sales-analytics"),
    path("bookings/<int:booking_id>/cancel", CancelBookingView.as_view(), name="booking-cancel"),
    path("events/<int:event_id>/book", CreateBookingView.as_view(), name="event-book"),
    path("payments/verify", VerifyPaymentView.as_view(), name="payment-verify"),
    path("payments/cancel", CancelPaymentAttemptView.as_view(), name="payment-cancel"),
]
