from django.conf import settings
from django.db import models
from django.db.models import Q

from .choices import ProviderKind


class LLMConnection(models.Model):
    """A workspace-wide way to reach a model provider (SPEC 6.1).

    ``params`` holds ``max_output_tokens``, ``context_window``, optional ``temperature``
    and ``extra`` (passed to the provider untouched). The API key is stored encrypted with
    ``agent.security.crypto``; ``agent.llm.registry.connection_config`` decrypts it.
    ``api_key_hint`` is ``crypto.secret_hint(key)``, set with the key, so a list never
    decrypts.

    ``last_check_*`` store the last "Test connection" (``llm.base.ConnectionCheck``):
    ``last_check_supports_tools`` is None when the check could not tell. SPEC 6.1: a
    connection whose model cannot call tools can be saved but not used for a conversation
    (see ``supports_tools``). Changing ``default_model`` does not clear them; the stored
    ``last_check_model`` says which model was tested.
    """

    name = models.CharField(max_length=100, unique=True)
    provider = models.CharField(
        max_length=40, choices=ProviderKind.choices, default=ProviderKind.OPENAI_COMPATIBLE
    )
    base_url = models.CharField(max_length=500, blank=True)
    encrypted_api_key = models.TextField(blank=True)
    api_key_hint = models.CharField(max_length=4, blank=True)
    default_model = models.CharField(max_length=200, blank=True)
    models_cache = models.JSONField(default=list, blank=True)
    params = models.JSONField(default=dict, blank=True)
    is_default = models.BooleanField(default=False)
    enabled = models.BooleanField(default=True)
    last_check_ok = models.BooleanField(null=True, blank=True)
    last_check_message = models.TextField(blank=True)
    last_check_model = models.CharField(max_length=200, blank=True)
    last_check_supports_tools = models.BooleanField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_llm_connection"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"], condition=Q(is_default=True),
                name="agent_one_default_connection",
            ),
            models.CheckConstraint(
                condition=Q(is_default=False) | Q(enabled=True),
                name="agent_default_connection_enabled",
            ),
        ]

    def __str__(self):
        return self.name

    def model_for(self, model: str = "") -> str:
        """The model a request uses: ``model``, else ``default_model``, else the first model
        the server listed (the default model is optional)."""
        if model or self.default_model:
            return model or self.default_model
        return next((row["id"] for row in self.models_cache or []
                     if isinstance(row, dict) and isinstance(row.get("id"), str)), "")

    def model_info(self, model: str = "") -> dict:
        """The cached metadata of ``model`` (default: ``model_for()``), or {}."""
        model = self.model_for(model)
        return next((row for row in self.models_cache or []
                     if isinstance(row, dict) and row.get("id") == model), {})

    def supports_tools(self, model: str = "") -> bool | None:
        """Whether the last successful check found that ``model`` (default: the
        connection's ``default_model``) can call tools; None when that model was never
        checked successfully, or the check could not tell."""
        model = self.model_for(model)
        if not self.last_check_ok or self.last_check_model != model:
            return None
        return self.last_check_supports_tools
