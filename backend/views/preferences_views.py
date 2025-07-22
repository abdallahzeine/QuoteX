from django.shortcuts import render, redirect
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from ..models import UserPreferences
from ..forms.preferences_forms import UserPreferencesForm


@require_http_methods(["GET", "POST"])
def user_preferences_view(request):
    """
    View for managing global application preferences.
    """
    # Get or create global preferences
    preferences = UserPreferences.get_global()
    
    if request.method == "POST":
        form = UserPreferencesForm(request.POST, instance=preferences)
        if form.is_valid():
            form.save()
            messages.success(request, "Global preferences updated successfully!")
            return redirect('user_preferences')
    else:
        form = UserPreferencesForm(instance=preferences)
    
    context = {
        'form': form,
        'preferences': preferences,
    }
    
    return render(request, 'backend/preferences/user_preferences.html', context)
