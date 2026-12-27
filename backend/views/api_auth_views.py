import threading

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def _user_payload(user):
    return {"id": user.id, "username": user.username}


class SessionCSRF(SessionAuthentication):
    """Always enforce CSRF — DRF skips it for anonymous callers."""

    def authenticate(self, request):
        self.enforce_csrf(request)
        user = getattr(request._request, "user", None)
        if not user or not user.is_active:
            return None
        return (user, None)


_username_validator = UnicodeUsernameValidator()
_setup_lock = threading.Lock()


@method_decorator(ensure_csrf_cookie, name="dispatch")
class SetupView(APIView):
    """First-run account creation.

    GET reports whether the database has zero user accounts (and seeds the CSRF
    cookie). POST creates the initial administrator account and signs them in,
    strictly only while zero users exist, checked inside a write-serialized
    transaction so concurrent requests cannot race.
    """

    authentication_classes = [SessionCSRF]
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"needs_setup": not User.objects.exists()})

    def post(self, request):
        with _setup_lock:
            if User.objects.exists():
                return Response(
                    {"detail": "An account already exists. Please sign in."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            raw_username = request.data.get("username")
            raw_password = request.data.get("password")
            raw_confirm = request.data.get("password_confirm")

            username = raw_username.strip() if isinstance(raw_username, str) else ""
            password = raw_password if isinstance(raw_password, str) else ""
            confirm = raw_confirm if isinstance(raw_confirm, str) else ""

            errors: dict[str, list[str]] = {}

            if not username:
                errors["username"] = ["Please enter a username."]
            elif len(username) > 150:
                errors["username"] = ["Username must be 150 characters or fewer."]
            else:
                try:
                    _username_validator(username)
                except ValidationError as exc:
                    errors["username"] = list(exc.messages)

            if not password:
                errors["password"] = ["Please enter a password."]
            else:
                try:
                    validate_password(password, user=User(username=username))
                except ValidationError as exc:
                    errors["password"] = list(exc.messages)

            if not confirm:
                errors["password_confirm"] = ["Please enter your password a second time."]
            elif password and password != confirm:
                errors["password_confirm"] = ["Passwords do not match."]

            if errors:
                return Response(errors, status=status.HTTP_400_BAD_REQUEST)

            try:
                with transaction.atomic():
                    # SQLite uses BEGIN IMMEDIATE (settings.DATABASES OPTIONS) so
                    # concurrent transactions serialize across processes; the lock
                    # also serializes threads inside the same Waitress process.
                    if User.objects.select_for_update().exists():
                        return Response(
                            {"detail": "An account already exists. Please sign in."},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                    user = User.objects.create_superuser(
                        username=username,
                        email="",
                        password=password,
                    )
            except IntegrityError:
                return Response(
                    {"detail": "An account already exists. Please sign in."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            login(request, user)
            request.session.set_expiry(60 * 60 * 24 * 14)
            return Response(_user_payload(user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = [SessionCSRF]
    permission_classes = [AllowAny]

    def post(self, request):
        user = authenticate(
            request,
            username=request.data.get("username") or "",
            password=request.data.get("password") or "",
        )
        if user is None:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request, user)
        if request.data.get("remember_me"):
            request.session.set_expiry(60 * 60 * 24 * 14)
        else:
            request.session.set_expiry(0)
        return Response(_user_payload(user))


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    def get(self, request):
        return Response(_user_payload(request.user))
