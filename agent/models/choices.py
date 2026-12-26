"""Status and enum values of the data model (SPEC 5, 6, 7, 8.5, 9, 11).

Tool risk is ``agent.tools.base.Risk``, shared by the tool contract and ``ToolCall``.
"""

from django.db import models


class ProviderKind(models.TextChoices):
    OPENAI_COMPATIBLE = "openai_compatible", "OpenAI-compatible"
    ANTHROPIC_COMPATIBLE = "anthropic_compatible", "Anthropic-compatible"
    GOOGLE = "google", "Google API"


class ThinkingLevel(models.TextChoices):
    """How much a reasoning model may think; empty leaves it to the model."""

    DEFAULT = "", "Model default"
    OFF = "off", "Off"
    MINIMAL = "minimal", "Minimal"
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"
    XHIGH = "xhigh", "Extra high"
    MAX = "max", "Maximum"


class PermissionMode(models.TextChoices):
    ASK = "ask", "Ask"
    AUTO = "auto", "Auto"
    FULL_AUTO = "full_auto", "Full auto"


class PolicyRule(models.TextChoices):
    ALLOW = "allow", "Allow"
    ASK = "ask", "Ask"
    DENY = "deny", "Deny"


class SearchBackendKind(models.TextChoices):
    DUCKDUCKGO = "duckduckgo", "DuckDuckGo"
    BRAVE = "brave", "Brave"
    SEARXNG = "searxng", "SearXNG"


class MemoryWriteMode(models.TextChoices):
    AUTO = "auto", "Auto"
    ASK = "ask", "Ask"
    OFF = "off", "Off"


class MessageRole(models.TextChoices):
    USER = "user", "User"
    ASSISTANT = "assistant", "Assistant"


class RunStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    AWAITING_APPROVAL = "awaiting_approval", "Awaiting approval"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"
    INTERRUPTED = "interrupted", "Interrupted"


# At most one run per conversation may be in one of these (SPEC 5). An interrupted run is
# not active: the user may send a new message, and resuming it is then refused, because
# only a conversation's latest run can be resumed. A failed or interrupted run can be
# resumed (runtime.runs.resume, runtime.loop.RESUMABLE_STATUSES).
ACTIVE_RUN_STATUSES = (RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.AWAITING_APPROVAL)
FINAL_RUN_STATUSES = (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED)


class ToolCallStatus(models.TextChoices):
    PENDING_APPROVAL = "pending_approval", "Pending approval"
    APPROVED = "approved", "Approved"
    DENIED = "denied", "Denied"
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


class DecisionSource(models.TextChoices):
    """Who decided a tool call (``ToolCall.decided_by``), in SPEC 8.5 order."""

    POLICY = "policy", "Tool policy"
    TAINT = "taint", "Taint rule"
    GRANT = "grant", "Conversation grant"
    MODE = "mode", "Permission mode"
    SERVER = "server", "MCP server setting"
    MEMORY_MODE = "memory_mode", "Memory write mode"
    USER = "user", "User"
    VALIDATION = "validation", "Argument validation"


class EventType(models.TextChoices):
    RUN_STATUS = "run.status"
    MESSAGE_START = "message.start"
    TEXT_DELTA = "text.delta"
    TOOL_START = "tool.start"
    TOOL_APPROVAL_REQUIRED = "tool.approval_required"
    TOOL_END = "tool.end"
    MESSAGE_END = "message.end"
    CONTEXT_COMPACTED = "context.compacted"
    RUN_ERROR = "run.error"


class McpTransport(models.TextChoices):
    STDIO = "stdio", "stdio"
    STREAMABLE_HTTP = "streamable_http", "Streamable HTTP"


class McpApproval(models.TextChoices):
    ASK = "ask", "Ask"
    AUTO = "auto", "Auto"


class McpStatus(models.TextChoices):
    UNKNOWN = "unknown", "Not tested"
    OK = "ok", "OK"
    ERROR = "error", "Error"


class MemoryScope(models.TextChoices):
    USER = "user", "User"
    WORKSPACE = "workspace", "Workspace"


class MemoryKind(models.TextChoices):
    PREFERENCE = "preference", "Preference"
    FACT = "fact", "Fact"
    INSTRUCTION = "instruction", "Instruction"


class MemorySource(models.TextChoices):
    USER = "user", "User"
    AGENT = "agent", "Agent"
