from django.db import models
from django.db.models import Q

from agent.tools.base import Risk

from .choices import (
    ACTIVE_RUN_STATUSES,
    DecisionSource,
    EventType,
    RunStatus,
    ToolCallStatus,
)


class Run(models.Model):
    """One execution of the loop for a user message (SPEC 7.1, 7.2).

    ``tainted`` turns true once the run has read web or MCP content (SPEC 8.5).

    Active time (the ``max_run_seconds`` budget, SPEC 7.5) counts only while a worker runs
    the loop: ``active_since`` is set when ``loop.advance`` claims the run and cleared,
    with the elapsed seconds added to ``active_seconds``, whenever the run leaves
    ``running``. Approval waits and process downtime are not counted
    (``runtime.limits.active_seconds``).
    """

    conversation = models.ForeignKey(
        "agent.Conversation", on_delete=models.CASCADE, related_name="runs"
    )
    status = models.CharField(max_length=20, choices=RunStatus.choices, default=RunStatus.QUEUED)
    steps = models.PositiveIntegerField(default=0)
    usage = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    cancel_requested = models.BooleanField(default=False)
    tainted = models.BooleanField(default=False)
    active_seconds = models.FloatField(default=0)
    active_since = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "agent_run"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation"], condition=Q(status__in=ACTIVE_RUN_STATUSES),
                name="agent_one_active_run_per_conversation",
            ),
        ]

    def __str__(self):
        return f"Run {self.pk} ({self.status})"


class ToolCall(models.Model):
    """The audit record of one tool call, including denied and failed ones (SPEC 8.1).

    ``message_seq`` is the seq of the assistant message that holds the ``tool_use`` block;
    with ``tool_use_id`` it identifies the call even when a provider reuses ids across
    messages (unique per run; the adapter makes ids unique within one message).
    ``result`` is the truncated content; ``refs`` is a list of ``ObjectRef.to_json()``.
    """

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="tool_calls")
    message_seq = models.PositiveIntegerField()
    tool_use_id = models.CharField(max_length=128)
    name = models.CharField(max_length=64)
    source = models.CharField(max_length=80)
    risk = models.CharField(max_length=20, choices=Risk.choices)
    arguments = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20, choices=ToolCallStatus.choices, default=ToolCallStatus.RUNNING
    )
    result_summary = models.CharField(max_length=500, blank=True)
    result = models.JSONField(null=True, blank=True)
    refs = models.JSONField(default=list, blank=True)
    error = models.TextField(blank=True)
    decided_by = models.CharField(max_length=20, choices=DecisionSource.choices, blank=True)
    decision_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "agent_tool_call"
        ordering = ["id"]
        indexes = [models.Index(fields=["run", "tool_use_id"], name="agent_toolcall_use")]
        constraints = [
            models.UniqueConstraint(fields=["run", "message_seq", "tool_use_id"],
                                    name="agent_tool_call_unique_use"),
        ]

    def __str__(self):
        return f"{self.name} ({self.status})"


class RunEvent(models.Model):
    """The transport log the chat page polls (SPEC 7.7). Every payload carries ``v``."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="events")
    seq = models.PositiveIntegerField()
    type = models.CharField(max_length=40, choices=EventType.choices)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "agent_run_event"
        ordering = ["run", "seq"]
        constraints = [
            models.UniqueConstraint(fields=["run", "seq"], name="agent_run_event_seq_unique"),
        ]

    def __str__(self):
        return f"{self.run_id}#{self.seq} {self.type}"
