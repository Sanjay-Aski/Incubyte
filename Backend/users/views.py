from rest_framework import generics, permissions
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .serializers import CurrentUserSerializer, RegisterSerializer

@require_GET
def health(request):
    """Report API and database availability for health checks."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ok", "database": "ok"})
    except Exception:
        return JsonResponse({"status": "unavailable", "database": "error"}, status=503)


class RegisterView(generics.CreateAPIView):
    """Create a user account without requiring an existing session."""
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class LoginView(TokenObtainPairView):
    """Issue access and refresh tokens for valid user credentials."""
    permission_classes = [permissions.AllowAny]


class CurrentUserView(RetrieveAPIView):
    """Return the profile belonging to the authenticated access token."""
    serializer_class = CurrentUserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        """Use the token's user instead of accepting a user ID from the URL."""
        return self.request.user
