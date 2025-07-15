"""
Context processors to make common data available across all templates.
"""
from .models import UserPreferences


def user_preferences(request):
    """
    Add user API configuration to template context.
    Makes Google API key available for OCR functionality.
    """
    if request.user.is_authenticated:
        try:
            preferences = UserPreferences.objects.get(user=request.user)
            return {
                'user_preferences': preferences,
            }
        except UserPreferences.DoesNotExist:
            # Create default preferences if they don't exist
            preferences = UserPreferences.objects.create(user=request.user)
            return {
                'user_preferences': preferences,
            }
    
    # Default values for non-authenticated users
    return {
        'user_preferences': None,
    }
