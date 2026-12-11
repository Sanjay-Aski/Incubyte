from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("event_code", "name", "category", "starts_at", "ticket_price", "seats_available")
    list_filter = ("category", "starts_at")
    search_fields = ("event_code", "name", "venue")
