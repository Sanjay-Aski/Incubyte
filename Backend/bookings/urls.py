from django.urls import path

from .views import CancelBookingView, CreateBookingView, MyBookingsView

urlpatterns = [
    path("bookings/me", MyBookingsView.as_view(), name="my-bookings"),
    path("bookings/<int:booking_id>/cancel", CancelBookingView.as_view(), name="booking-cancel"),
    path("events/<int:event_id>/book", CreateBookingView.as_view(), name="event-book"),
]
