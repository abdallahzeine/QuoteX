from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from ..models import UserPreferences
from ..forms.preferences_forms import UserPreferencesForm

# Template paths
PREFERENCES_TEMPLATE = "backend/preferences/user_preferences.html"


@login_required
def user_preferences(request):
    """Handle user preferences view and updates."""
    # Get or create user preferences
    preferences, created = UserPreferences.objects.get_or_create(user=request.user)
    
    if request.method == "POST":
        form = UserPreferencesForm(request.POST, instance=preferences)
        if form.is_valid():
            form.save()
            messages.success(
                request, 
                "✅ Your preferences have been updated successfully! Changes are now active across the application."
            )
            return redirect("user_preferences")
        else:
            messages.error(request, "❌ Please correct the errors below.")
    else:
        form = UserPreferencesForm(instance=preferences)
    
    context = {
        "form": form,
        "preferences": preferences,
        "is_new": created,
    }
    
    return render(request, PREFERENCES_TEMPLATE, context)
