from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from ..forms.auth_forms import LoginForm

# Template paths
LOGIN_TEMPLATE = "auth/login.html"


def user_login(request):
    """Handle user login."""
    # Redirect if already logged in
    if request.user.is_authenticated:
        return redirect('dashboard')
    
    # Clear any existing messages (like logout messages) when loading login page fresh
    if request.method == "GET":
        storage = messages.get_messages(request)
        storage.used = True  # Mark all messages as used/consumed
    
    if request.method == "POST":
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            
            # Redirect to next URL if provided, otherwise dashboard
            next_url = request.GET.get('next', 'dashboard')
            return redirect(next_url)
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = LoginForm()
    
    context = {
        "form": form,
    }
    
    return render(request, LOGIN_TEMPLATE, context)


@login_required
def user_logout(request):
    """Handle user logout."""
    logout(request)
    # Don't add logout message since it will show on login page
    return redirect('login')
