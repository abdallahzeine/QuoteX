"""
Middleware for user preferences management.
"""
from django.utils.deprecation import MiddlewareMixin
from .models import UserPreferences


class UserPreferencesMiddleware(MiddlewareMixin):
    """
    Middleware to ensure every authenticated user has preferences.
    Creates default preferences if they don't exist.
    """
    
    def process_request(self, request):
        """
        Check if authenticated user has preferences, create if not.
        """
        if hasattr(request, 'user') and request.user.is_authenticated:
            try:
                # Try to get existing preferences
                request.user.preferences
            except UserPreferences.DoesNotExist:
                # Create default preferences for the user
                UserPreferences.objects.create(user=request.user)
        
        return None
