"""
Utility functions for user preferences.
"""
from django.conf import settings
from django.core.cache import cache
from .models import UserPreferences


def get_user_preferences():
    """
    Returns a UserPreferences instance with default values if none exists.
    This function now returns global preferences instead of user-specific ones.
    """
    # Try to get from cache first
    cache_key = 'global_preferences'
    preferences = cache.get(cache_key)
    
    if preferences is None:
        # Get or create global preferences
        preferences = UserPreferences.get_global()
        # Cache for 1 hour
        cache.set(cache_key, preferences, 3600)
    
    return preferences


def get_user_preferences_legacy(user):
    """
    Legacy function for backward compatibility.
    Returns global preferences regardless of user.
    """
    return get_user_preferences()


def get_user_currency_format(user, amount):
    """
    Format a monetary amount according to user preferences.
    """
    preferences = get_user_preferences()
    if not amount:
        return f"{preferences.currency_symbol}0{'.' + '0' * preferences.decimal_places if preferences.decimal_places > 0 else ''}"
    
    format_string = f"{{:.{preferences.decimal_places}f}}"
    formatted_amount = format_string.format(float(amount))
    return f"{preferences.currency_symbol}{formatted_amount}"


def get_user_items_per_page(user, default=10):
    """
    Get user's preferred items per page with fallback.
    """
    preferences = get_user_preferences()
    return getattr(preferences, 'items_per_page', default)


def get_user_default_tax_rate(user, default=0.150):
    """
    Get user's default tax rate with fallback.
    """
    preferences = get_user_preferences()
    return getattr(preferences, 'default_tax_rate', default)
