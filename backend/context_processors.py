"""
Context processors to make common data available across all templates.
"""
from django.conf import settings
from .models import UserPreferences


def global_preferences(request):
    """
    Add global preferences to the template context.
    """
    try:
        preferences = UserPreferences.get_global()
    except Exception:
        # If there's any issue, create default preferences
        preferences = UserPreferences.get_or_create_global()
    
    return {
        'global_preferences': preferences,
    }
