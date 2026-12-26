from django.conf import settings
from django.db import models

from .choices import MessageRole, PermissionMode, ThinkingLevel


class Conversation(models.Model):
    """A user's chat with the agent (SPEC 5, 7.3, 8.5).

    ``grants`` lists tool names the user allowed "always" in this conversation.
    ``summary`` replaces every message with ``seq <= summary_upto_seq`` in the model's
    window (SPEC 7.4); those messages stay in the table for the chat page.
    """

    TITLE_LENGTH = 60

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agent_conversations"
    )
    title = models.CharField(max_length=200, blank=True)
    connection = models.ForeignKey(
        "agent.LLMConnection", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="conversations",
    )
    model = models.CharField(max_length=200, blank=True)
    permission_mode = models.CharField(
        max_length=20, choices=PermissionMode.choices, default=PermissionMode.AUTO
    )
    use_memory = models.BooleanField(default=True)  # always on; kept for old rows
    thinking = models.CharField(max_length=10, choices=ThinkingLevel.choices, blank=True,
                                default=ThinkingLevel.DEFAULT)
    grants = models.JSONField(default=list, blank=True)
    summary = models.TextField(blank=True)
    summary_upto_seq = models.PositiveIntegerField(default=0)
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_conversation"
        ordering = ["-updated_at", "-id"]
        indexes = [models.Index(fields=["owner", "-updated_at"], name="agent_conv_owner_recent")]

    def __str__(self):
        return self.title or f"Conversation {self.pk}"


class Message(models.Model):
    """One canonical message. ``content`` is ``agent.llm.types.content_to_json(blocks)``.

    Tool results are ``user`` messages made of ``tool_result`` blocks.
    """

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    seq = models.PositiveIntegerField()
    role = models.CharField(max_length=10, choices=MessageRole.choices)
    content = models.JSONField(default=list)
    usage = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "agent_message"
        ordering = ["conversation", "seq"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "seq"], name="agent_message_seq_unique"
            ),
        ]

    def __str__(self):
        return f"{self.conversation_id}#{self.seq} {self.role}"
