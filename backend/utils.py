"""
Utility functions for user preferences.
"""
from .models import UserPreferences


def get_user_preferences(user):
    """
    Get user preferences with fallback to defaults.
    Returns a UserPreferences instance with default values if none exists.
    """
    if not user or not user.is_authenticated:
        # Return default preferences for anonymous users
        return type('DefaultPreferences', (), {
            'currency_symbol': '﷼',
            'items_per_page': 10,
            'theme': 'light',
            'default_tax_rate': 0.150,
            'decimal_places': 2,
            'google_api_key': None,
        })()
    
    try:
        return UserPreferences.objects.get(user=user)
    except UserPreferences.DoesNotExist:
        # Create default preferences for the user
        return UserPreferences.objects.create(user=user)


def get_user_currency_format(user, amount):
    """
    Format a monetary amount according to user preferences.
    """
    preferences = get_user_preferences(user)
    if not amount:
        return f"{preferences.currency_symbol}0{'.' + '0' * preferences.decimal_places if preferences.decimal_places > 0 else ''}"
    
    format_string = f"{{:.{preferences.decimal_places}f}}"
    formatted_amount = format_string.format(float(amount))
    return f"{preferences.currency_symbol}{formatted_amount}"


def get_user_items_per_page(user, default=10):
    """
    Get user's preferred items per page with fallback.
    """
    preferences = get_user_preferences(user)
    return getattr(preferences, 'items_per_page', default)


def get_user_default_tax_rate(user, default=0.150):
    """
    Get user's default tax rate with fallback.
    """
    preferences = get_user_preferences(user)
    return getattr(preferences, 'default_tax_rate', default)
