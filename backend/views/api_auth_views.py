import threading

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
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

from ..models import RecoveryCode
from ..services import recovery

# "Remember me" lasts a year from the last time the app was opened.
REMEMBER_SECONDS = 60 * 60 * 24 * 365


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


def _text(data, key):
    value = data.get(key)
    return value if isinstance(value, str) else ""


def _new_password_errors(password, confirm, username):
    """Errors of a password typed twice."""
    errors: dict[str, list[str]] = {}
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
    return errors


def _wrong_current_password(request):
    if request.user.check_password(_text(request.data, "current_password")):
        return None
    return Response(
        {"current_password": ["That is not your current password."]},
        status=status.HTTP_400_BAD_REQUEST,
    )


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

            username = _text(request.data, "username").strip()
            password = _text(request.data, "password")
            confirm = _text(request.data, "password_confirm")

            errors = _new_password_errors(password, confirm, username)

            if not username:
                errors["username"] = ["Please enter a username."]
            elif len(username) > 150:
                errors["username"] = ["Username must be 150 characters or fewer."]
            else:
                try:
                    _username_validator(username)
                except ValidationError as exc:
                    errors["username"] = list(exc.messages)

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

            code = recovery.new_code(user)
            login(request, user)
            request.session.set_expiry(REMEMBER_SECONDS)
            return Response(
                {**_user_payload(user), "recovery_code": code},
                status=status.HTTP_201_CREATED,
            )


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
            request.session.set_expiry(REMEMBER_SECONDS)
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
        # The app asks this each time it opens: a remembered sign-in starts over.
        if not request.session.get_expire_at_browser_close():
            request.session.modified = True
        return Response(_user_payload(request.user))


class ChangePasswordView(APIView):
    """Stays signed in here; the password's other sessions end."""

    def post(self, request):
        refused = _wrong_current_password(request)
        if refused:
            return refused
        password = _text(request.data, "password")
        errors = _new_password_errors(
            password, _text(request.data, "password_confirm"), request.user.username
        )
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(password)
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecoveryCodeView(APIView):
    def get(self, request):
        return Response({"exists": RecoveryCode.objects.filter(user=request.user).exists()})

    def post(self, request):
        refused = _wrong_current_password(request)
        if refused:
            return refused
        return Response({"recovery_code": recovery.new_code(request.user)})


class ResetPasswordView(APIView):
    """A forgotten password: the recovery code stands in for it."""

    authentication_classes = [SessionCSRF]
    permission_classes = [AllowAny]

    def post(self, request):
        username = _text(request.data, "username").strip()
        code = _text(request.data, "recovery_code").strip()
        password = _text(request.data, "password")
        # Typing mistakes are reported before the code is tried.
        errors = _new_password_errors(
            password, _text(request.data, "password_confirm"), username
        )
        if not username:
            errors["username"] = ["Please enter your username."]
        if not code:
            errors["recovery_code"] = ["Please enter your recovery code."]
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            next_code = recovery.reset_password(username, code, password)
        except recovery.Locked as locked:
            plural = "" if locked.minutes == 1 else "s"
            return Response(
                {"detail": f"Too many tries. Wait {locked.minutes} minute{plural} and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if next_code is None:
            return Response(
                {"detail": "The username or recovery code is not right."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"recovery_code": next_code})
