from django.db import models

from .choices import McpApproval, McpStatus, McpTransport


class McpServer(models.Model):
    """A workspace-wide MCP server (SPEC 9.1).

    ``encrypted_env`` and ``encrypted_headers`` hold a JSON object encrypted with
    ``agent.security.crypto.encrypt_json``. ``slug`` names the server in tool names
    (``mcp__<slug>__<tool>``).
    """

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=40, unique=True)
    transport = models.CharField(
        max_length=20, choices=McpTransport.choices, default=McpTransport.STDIO
    )
    command = models.CharField(max_length=500, blank=True)
    args = models.JSONField(default=list, blank=True)
    encrypted_env = models.TextField(blank=True)
    url = models.CharField(max_length=500, blank=True)
    encrypted_headers = models.TextField(blank=True)
    approval = models.CharField(
        max_length=10, choices=McpApproval.choices, default=McpApproval.ASK
    )
    disabled_tools = models.JSONField(default=list, blank=True)
    timeout_s = models.PositiveIntegerField(default=60)
    enabled = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=McpStatus.choices, default=McpStatus.UNKNOWN)
    last_error = models.TextField(blank=True)
    tools_cache = models.JSONField(default=list, blank=True)
    tools_fetched_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_mcp_server"
        ordering = ["name"]

    def __str__(self):
        return self.name
