"""The recovery code: the only way back in when the password is forgotten."""

import math
import re
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from ..models import RecoveryCode, RecoveryGuard

# No I, L, O or U: they are misread when copied by hand.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
GROUPS, GROUP_LENGTH = 5, 5
MAX_TRIES = 5
LOCK_FOR = timedelta(minutes=15)


class Locked(Exception):
    def __init__(self, until):
        super().__init__(until)
        self.minutes = max(1, math.ceil((until - timezone.now()).total_seconds() / 60))


def _normalise(code):
    """What was typed, without its spacing and with look-alikes read as digits."""
    return re.sub(r"[\s-]", "", code).upper().translate(str.maketrans("OIL", "011"))


def new_code(user):
    """Give `user` a new code, ending the old one. Only its hash is kept."""
    code = "-".join(
        "".join(secrets.choice(ALPHABET) for _ in range(GROUP_LENGTH)) for _ in range(GROUPS)
    )
    RecoveryCode.objects.update_or_create(
        user=user, defaults={"code_hash": make_password(_normalise(code))}
    )
    return code


def _count_try():
    """Count one guess before it is checked, so that guesses sent together
    cannot slip past the limit."""
    with transaction.atomic():
        guard, _ = RecoveryGuard.objects.get_or_create(pk=1)
        now = timezone.now()
        if guard.locked_until and guard.locked_until > now:
            raise Locked(guard.locked_until)
        guard.failures += 1
        guard.locked_until = None
        if guard.failures >= MAX_TRIES:
            guard.failures = 0
            guard.locked_until = now + LOCK_FOR
        guard.save()


def reset_password(username, code, password):
    """Set a new password with the recovery code. Returns the next code, or
    None when the username or the code is wrong. Raises Locked."""
    _count_try()
    user = User.objects.filter(username=username, is_active=True).first()
    record = RecoveryCode.objects.filter(user=user).first() if user else None
    typed = _normalise(code)
    if record is None:
        make_password(typed)  # as slow as a real check
        return None
    if not check_password(typed, record.code_hash):
        return None
    with transaction.atomic():
        # Used once: of two requests with the same code, one finds it gone.
        if not RecoveryCode.objects.filter(pk=record.pk, code_hash=record.code_hash).exists():
            return None
        user.set_password(password)
        user.save(update_fields=["password"])
        RecoveryGuard.objects.filter(pk=1).update(failures=0, locked_until=None)
        return new_code(user)
