"""
Custom template tags and filters for global preferences and formatting.
"""
from django import template
from django.conf import settings
from django.core.cache import cache
from ..models import UserPreferences

register = template.Library()


@register.filter
def currency_format(value, user=None):
    """
    Format a monetary value with the global preferred currency symbol and decimal places.
    Usage: {{ amount|currency_format }}
    """
    if not value:
        return ""
    
    try:
        preferences = UserPreferences.get_global()
        currency_symbol = getattr(preferences, 'currency_symbol', '﷼')
        decimal_places = getattr(preferences, 'decimal_places', 2)
    except Exception:
        currency_symbol = "﷼"
        decimal_places = 2
    
    # Format the value with the specified decimal places
    format_string = f"{{:.{decimal_places}f}}"
    formatted_value = format_string.format(float(value))
    
    return f"{currency_symbol}{formatted_value}"


@register.simple_tag(takes_context=True)
def user_currency_symbol(context):
    """
    Get the global currency symbol.
    Usage: {% user_currency_symbol %}
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'currency_symbol', '﷼')
    except Exception:
        return "﷼"


@register.simple_tag(takes_context=True)
def user_decimal_places(context):
    """
    Get the global decimal places preference.
    Usage: {% user_decimal_places %}
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'decimal_places', 2)
    except Exception:
        return 2


@register.filter
def format_currency_with_decimals(value, decimal_places=2):
    """
    Format a monetary value with specific decimal places.
    Usage: {{ amount|format_currency_with_decimals:user_preferences.decimal_places }}
    """
    if not value:
        return ""
    
    format_string = f"{{:.{decimal_places}f}}"
    return format_string.format(float(value))


@register.inclusion_tag('components/currency_display.html', takes_context=True)
def display_currency(context, amount, css_class=""):
    """
    Display currency with global preferences in a consistent format.
    Usage: {% display_currency quote.total "font-bold text-lg" %}
    """
    try:
        preferences = UserPreferences.get_global()
        currency_symbol = getattr(preferences, 'currency_symbol', '﷼')
        decimal_places = getattr(preferences, 'decimal_places', 2)
    except Exception:
        currency_symbol = "﷼"
        decimal_places = 2
    
    format_string = f"{{:.{decimal_places}f}}"
    formatted_amount = format_string.format(float(amount)) if amount else "0.00"
    
    return {
        'currency_symbol': currency_symbol,
        'formatted_amount': formatted_amount,
        'css_class': css_class,
        'raw_amount': amount
    }


@register.simple_tag(takes_context=True)
def get_currency_symbol(context):
    """
    Get the currency symbol from global preferences.
    Returns a default symbol if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'currency_symbol', '﷼')
    except Exception:
        return '﷼'


@register.simple_tag(takes_context=True)
def get_items_per_page(context):
    """
    Get the items per page from global preferences.
    Returns a default value if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'items_per_page', 10)
    except Exception:
        return 10


@register.simple_tag(takes_context=True)
def get_default_tax_rate(context):
    """
    Get the default tax rate from global preferences.
    Returns a default value if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'default_tax_rate', 0.15)
    except Exception:
        return 0.15


@register.simple_tag(takes_context=True)
def get_decimal_places(context):
    """
    Get the decimal places from global preferences.
    Returns a default value if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'decimal_places', 2)
    except Exception:
        return 2


@register.simple_tag(takes_context=True)
def get_google_api_key(context):
    """
    Get the Google API key from global preferences.
    Returns None if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'google_api_key', None)
    except Exception:
        return None


@register.simple_tag(takes_context=True)
def get_theme(context):
    """
    Get the theme from global preferences.
    Returns a default value if not set.
    """
    try:
        preferences = UserPreferences.get_global()
        return getattr(preferences, 'theme', 'light')
    except Exception:
        return 'light'



