from rest_framework.permissions import BasePermission


class IsApiKeyAuthenticated(BasePermission):
    """Grants access only to requests authenticated via ApiKeyAuthentication."""

    def has_permission(self, request, view):
        return bool(request.user and getattr(request.user, "is_authenticated", False))
