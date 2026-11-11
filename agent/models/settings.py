from django.db import models
from django.db.models import Q

from .choices import MemoryWriteMode, PermissionMode, PolicyRule, SearchBackendKind


class AgentSettings(models.Model):
    """Workspace agent settings: a single row (pk 1), created on first read (SPEC 5).

    ``limits`` overrides keys of ``agent_conf.LIMITS``. The search key is encrypted;
    ``search_key_hint`` is its ``crypto.secret_hint``, set with it.
    """

    SINGLETON_PK = 1

    default_permission_mode = models.CharField(
        max_length=20, choices=PermissionMode.choices, default=PermissionMode.AUTO
    )
    custom_instructions = models.TextField(blank=True)
    search_backend = models.CharField(
        max_length=20, choices=SearchBackendKind.choices, default=SearchBackendKind.DUCKDUCKGO
    )
    encrypted_search_key = models.TextField(blank=True)
    search_key_hint = models.CharField(max_length=4, blank=True)
    search_base_url = models.CharField(max_length=500, blank=True)
    memory_write_mode = models.CharField(
        max_length=10, choices=MemoryWriteMode.choices, default=MemoryWriteMode.AUTO
    )
    disabled_builtin_skills = models.JSONField(default=list, blank=True)
    limits = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_settings"
        verbose_name_plural = "agent settings"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="agent_settings_singleton"),
        ]

    def __str__(self):
        return "Agent settings"

    @classmethod
    def load(cls) -> "AgentSettings":
        settings_row, _ = cls.objects.get_or_create(pk=cls.SINGLETON_PK)
        return settings_row


class ToolPolicy(models.Model):
    """A workspace override of the permission mode for one tool (SPEC 8.5)."""

    tool_name = models.CharField(max_length=64, unique=True)
    rule = models.CharField(max_length=10, choices=PolicyRule.choices, default=PolicyRule.ASK)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_tool_policy"
        ordering = ["tool_name"]
        verbose_name_plural = "tool policies"

    def __str__(self):
        return f"{self.tool_name}: {self.rule}"
