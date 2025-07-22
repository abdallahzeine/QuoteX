"""
Middleware for user preferences management.
"""
from django.utils.deprecation import MiddlewareMixin
from django.core.cache import cache
from .models import UserPreferences


class UserPreferencesMiddleware(MiddlewareMixin):
    """
    Middleware to ensure global preferences are available in the request.
    """
    
    def process_request(self, request):
        """
        Add global preferences to the request object.
        """
        # Get or create global preferences
        try:
            preferences = UserPreferences.get_global()
        except Exception:
            # If there's any issue, create default preferences
            preferences = UserPreferences.get_or_create_global()
        
        # Add preferences to request
        request.global_preferences = preferences
        
        return None
