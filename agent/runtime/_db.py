"""Bounded retries for short, rollback-safe database operations, never tool/model work."""

from functools import wraps
import time

from django.db import OperationalError


def retry_locked(operation):
    @wraps(operation)
    def retry(*args, **kwargs):
        for attempt in range(4):
            try:
                return operation(*args, **kwargs)
            except OperationalError as error:
                if 'locked' not in str(error).lower() or attempt == 3:
                    raise
                time.sleep(0.05 * 2 ** attempt)
    return retry
