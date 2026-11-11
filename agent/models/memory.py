from django.conf import settings
from django.db import models
from django.db.models import Q

from .choices import MemoryKind, MemoryScope, MemorySource


class MemoryItem(models.Model):
    """A durable note the agent uses across conversations (SPEC 11.1).

    ``owner`` is set for ``user`` items and null for ``workspace`` items.
    """

    scope = models.CharField(max_length=10, choices=MemoryScope.choices, default=MemoryScope.USER)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
        related_name="agent_memory_items",
    )
    kind = models.CharField(max_length=20, choices=MemoryKind.choices, default=MemoryKind.FACT)
    title = models.CharField(max_length=120)
    content = models.TextField(max_length=2000, blank=True)
    pinned = models.BooleanField(default=False)
    enabled = models.BooleanField(default=True)
    source = models.CharField(max_length=10, choices=MemorySource.choices, default=MemorySource.USER)
    source_conversation = models.ForeignKey(
        "agent.Conversation", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="memory_items",
    )
    use_count = models.PositiveIntegerField(default=0)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_memory_item"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(scope=MemoryScope.USER, owner__isnull=False)
                           | Q(scope=MemoryScope.WORKSPACE, owner__isnull=True)),
                name="agent_memory_owner_matches_scope",
            ),
        ]

    def __str__(self):
        return self.title
