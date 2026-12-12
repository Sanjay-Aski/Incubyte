from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from django.test import TestCase


User = get_user_model()


class HealthEndpointTests(TestCase):
    def test_health_returns_ok(self):
        response = self.client.get('/api/health')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'database': 'ok'})


class AuthenticationApiTests(APITestCase):
    def test_register_and_login_returns_jwt_pair(self):
        registration = self.client.post("/api/auth/register", {
            "username": "new-ticket-fan",
            "email": "fan@example.com",
            "password": "Quite strong test password 734!",
        }, format="json")

        self.assertEqual(registration.status_code, 201)
        self.assertNotIn("password", registration.data)
        user = User.objects.get(username="new-ticket-fan")
        self.assertTrue(user.check_password("Quite strong test password 734!"))
        self.assertFalse(user.is_staff)

        login = self.client.post("/api/auth/login", {
            "username": "new-ticket-fan",
            "password": "Quite strong test password 734!",
        }, format="json")

        self.assertEqual(login.status_code, 200)
        self.assertIn("access", login.data)
        self.assertIn("refresh", login.data)

    def test_invalid_login_does_not_issue_a_token(self):
        User.objects.create_user(username="fan", password="Quite strong test password 734!")

        response = self.client.post("/api/auth/login", {
            "username": "fan",
            "password": "wrong-password",
        }, format="json")

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("access", response.data)

    def test_current_user_endpoint_requires_token_and_reports_staff_role(self):
        user = User.objects.create_user(username="host", password="Quite strong test password 734!", is_staff=True)
        denied = self.client.get("/api/auth/me")
        self.assertEqual(denied.status_code, 401)

        self.client.force_authenticate(user=user)
        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "host")
        self.assertTrue(response.data["is_staff"])
