from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import Event


User = get_user_model()


class EventApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="attendee", password="Quite strong test password 734!")
        self.admin = User.objects.create_user(username="host", password="Quite strong test password 734!", is_staff=True)

    def event_payload(self, **overrides):
        payload = {
            "event_code": "JAZZ-001",
            "name": "Jazz in the Garden",
            "venue": "Riverside Hall",
            "category": "concert",
            "starts_at": (timezone.now() + timedelta(days=10)).isoformat(),
            "ticket_price": "25.00",
            "seats_available": 20,
        }
        payload.update(overrides)
        return payload

    def test_admin_can_create_event_but_regular_user_cannot(self):
        self.client.force_authenticate(user=self.user)
        denied = self.client.post("/api/events", self.event_payload(), format="json")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(Event.objects.count(), 0)

        self.client.force_authenticate(user=self.admin)
        created = self.client.post("/api/events", self.event_payload(), format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(Event.objects.get().event_code, "JAZZ-001")

    def test_duplicate_event_code_is_rejected_case_insensitively(self):
        Event.objects.create(**self.event_payload())
        self.client.force_authenticate(user=self.admin)

        response = self.client.post("/api/events", self.event_payload(event_code="jazz-001"), format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("event_code", response.data)
        self.assertEqual(Event.objects.count(), 1)

    def test_list_is_public_upcoming_only_and_searchable(self):
        Event.objects.create(**self.event_payload())
        Event.objects.create(**self.event_payload(
            event_code="OLD-001", name="Past Jazz", starts_at=timezone.now() - timedelta(days=1),
        ))
        Event.objects.create(**self.event_payload(event_code="ROCK-001", name="Rock Night"))

        response = self.client.get("/api/events/search", {"name": "jazz"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual([event["name"] for event in response.data], ["Jazz in the Garden"])

    def test_admin_can_add_seats_and_invalid_counts_do_not_change_inventory(self):
        event = Event.objects.create(**self.event_payload())
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(f"/api/events/{event.pk}/add-seats", {"seats": 5}, format="json")
        self.assertEqual(response.status_code, 200)
        event.refresh_from_db()
        self.assertEqual(event.seats_available, 25)

        for invalid in (0, -1, 1.5, "2", True):
            result = self.client.post(f"/api/events/{event.pk}/add-seats", {"seats": invalid}, format="json")
            self.assertEqual(result.status_code, 400)
            event.refresh_from_db()
            self.assertEqual(event.seats_available, 25)
