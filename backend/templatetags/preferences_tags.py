"""
Custom template tags and filters for user preferences and formatting.
"""
from django import template
from django.contrib.auth.models import AnonymousUser
from ..models import UserPreferences

register = template.Library()


@register.filter
def currency_format(value, user=None):
    """
    Format a monetary value with the user's preferred currency symbol and decimal places.
    Usage: {{ amount|currency_format:request.user }}
    """
    if not value:
        return ""
    
    # Default formatting
    currency_symbol = "﷼"
    decimal_places = 2
    
    # Get user preferences if user is provided and authenticated
    if user and not isinstance(user, AnonymousUser):
        try:
            preferences = UserPreferences.objects.get(user=user)
            currency_symbol = preferences.currency_symbol
            decimal_places = preferences.decimal_places
        except UserPreferences.DoesNotExist:
            pass
    
    # Format the value with the specified decimal places
    format_string = f"{{:.{decimal_places}f}}"
    formatted_value = format_string.format(float(value))
    
    return f"{currency_symbol}{formatted_value}"


@register.simple_tag(takes_context=True)
def user_currency_symbol(context):
    """
    Get the current user's currency symbol.
    Usage: {% user_currency_symbol %}
    """
    request = context.get('request')
    if request and hasattr(request, 'user') and not isinstance(request.user, AnonymousUser):
        try:
            preferences = UserPreferences.objects.get(user=request.user)
            return preferences.currency_symbol
        except UserPreferences.DoesNotExist:
            pass
    return "﷼"  # Default currency symbol


@register.simple_tag(takes_context=True)
def user_decimal_places(context):
    """
    Get the current user's decimal places preference.
    Usage: {% user_decimal_places %}
    """
    request = context.get('request')
    if request and hasattr(request, 'user') and not isinstance(request.user, AnonymousUser):
        try:
            preferences = UserPreferences.objects.get(user=request.user)
            return preferences.decimal_places
        except UserPreferences.DoesNotExist:
            pass
    return 2  # Default decimal places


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
    Display currency with user preferences in a consistent format.
    Usage: {% display_currency quote.total "font-bold text-lg" %}
    """
    request = context.get('request')
    currency_symbol = "﷼"
    decimal_places = 2
    
    if request and hasattr(request, 'user') and not isinstance(request.user, AnonymousUser):
        try:
            preferences = UserPreferences.objects.get(user=request.user)
            currency_symbol = preferences.currency_symbol
            decimal_places = preferences.decimal_places
        except UserPreferences.DoesNotExist:
            pass
    
    format_string = f"{{:.{decimal_places}f}}"
    formatted_amount = format_string.format(float(amount)) if amount else "0.00"
    
    return {
        'currency_symbol': currency_symbol,
        'formatted_amount': formatted_amount,
        'css_class': css_class,
        'raw_amount': amount
    }
