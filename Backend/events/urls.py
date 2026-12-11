from django.urls import path

from .views import AddSeatsView, EventDetailView, EventListView

urlpatterns = [
    path("events", EventListView.as_view(), name="event-list"),
    path("events/search", EventListView.as_view(), name="event-search"),
    path("events/<int:pk>/add-seats", AddSeatsView.as_view(), name="event-add-seats"),
    path("events/<int:pk>", EventDetailView.as_view(), name="event-detail"),
]
