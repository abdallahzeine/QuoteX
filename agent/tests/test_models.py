"""Data model rules that the schema enforces (SPEC 5)."""

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from agent.models import (
    ACTIVE_RUN_STATUSES,
    AgentSettings,
    Conversation,
    LLMConnection,
    McpServer,
    MemoryItem,
    Message,
    Run,
    RunEvent,
    Skill,
    SkillFile,
    ToolCall,
    ToolPolicy,
)
from agent.models.choices import (
    DecisionSource,
    EventType,
    McpApproval,
    McpStatus,
    McpTransport,
    MemoryKind,
    MemoryScope,
    MemorySource,
    MemoryWriteMode,
    MessageRole,
    PermissionMode,
    PolicyRule,
    ProviderKind,
    RunStatus,
    SearchBackendKind,
    ToolCallStatus,
)


def _values(choices):
    return {member.value for member in choices}


class SchemaTests(TestCase):
    def test_tables_use_the_agent_prefix(self):
        for model in apps.get_app_config("agent").get_models():
            with self.subTest(model=model.__name__):
                self.assertTrue(model._meta.db_table.startswith("agent_"))

    def test_foreign_keys_point_only_at_users_and_agent_tables(self):
        user_model = get_user_model()
        for model in apps.get_app_config("agent").get_models():
            for field in model._meta.get_fields():
                if field.is_relation and field.concrete and field.related_model:
                    with self.subTest(field=f"{model.__name__}.{field.name}"):
                        target = field.related_model
                        self.assertTrue(
                            target is user_model or target._meta.app_label == "agent"
                        )

    def test_status_and_enum_values_match_the_spec(self):
        self.assertEqual(_values(RunStatus), {
            "queued", "running", "awaiting_approval", "completed", "failed", "cancelled",
            "interrupted"})
        self.assertEqual(_values(ToolCallStatus), {
            "pending_approval", "approved", "denied", "running", "succeeded", "failed"})
        self.assertEqual(set(ACTIVE_RUN_STATUSES), {"queued", "running", "awaiting_approval"})
        self.assertEqual(_values(ProviderKind), {"openai_compatible", "anthropic_compatible", "google"})
        self.assertEqual(_values(PolicyRule), {"allow", "ask", "deny"})
        self.assertEqual(_values(PermissionMode), {"ask", "auto", "full_auto"})
        self.assertEqual(_values(MessageRole), {"user", "assistant"})
        self.assertEqual(_values(McpTransport), {"stdio", "streamable_http"})
        self.assertEqual(_values(McpApproval), {"ask", "auto"})
        self.assertEqual(_values(McpStatus), {"unknown", "ok", "error"})
        self.assertEqual(_values(MemoryScope), {"user", "workspace"})
        self.assertEqual(_values(MemoryKind), {"preference", "fact", "instruction"})
        self.assertEqual(_values(MemorySource), {"user", "agent"})
        self.assertEqual(_values(MemoryWriteMode), {"auto", "ask", "off"})
        self.assertEqual(_values(SearchBackendKind), {"duckduckgo", "brave", "searxng"})
        self.assertEqual(_values(EventType), {
            "run.status", "message.start", "text.delta", "tool.start",
            "tool.approval_required", "tool.end", "message.end", "context.compacted",
            "run.error"})
        self.assertTrue({"mode", "policy", "grant", "user", "taint", "server"}
                        <= _values(DecisionSource))


class ConstraintTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("owner", password="x")
        cls.conversation = Conversation.objects.create(owner=cls.user)

    def assertIntegrity(self, create):
        with self.assertRaises(IntegrityError), transaction.atomic():
            create()

    def test_message_seq_is_unique_per_conversation(self):
        Message.objects.create(conversation=self.conversation, seq=1, role="user", content=[])
        self.assertIntegrity(lambda: Message.objects.create(
            conversation=self.conversation, seq=1, role="assistant", content=[]))
        other = Conversation.objects.create(owner=self.user)
        Message.objects.create(conversation=other, seq=1, role="user", content=[])

    def test_one_active_run_per_conversation(self):
        for status in ACTIVE_RUN_STATUSES:
            with self.subTest(status=status):
                run = Run.objects.create(conversation=self.conversation, status=status)
                self.assertIntegrity(lambda: Run.objects.create(
                    conversation=self.conversation, status="queued"))
                run.status = RunStatus.COMPLETED
                run.save()
        Run.objects.create(conversation=self.conversation, status="interrupted")
        Run.objects.create(conversation=self.conversation, status="queued")

    def test_event_seq_is_unique_per_run(self):
        run = Run.objects.create(conversation=self.conversation)
        RunEvent.objects.create(run=run, seq=1, type="run.status", payload={"v": 1})
        self.assertIntegrity(lambda: RunEvent.objects.create(
            run=run, seq=1, type="text.delta", payload={"v": 1}))

    def test_tool_call_is_unique_per_run_message_and_tool_use_id(self):
        run = Run.objects.create(conversation=self.conversation)
        fields = dict(name="tax_list", source="erp", risk="read")
        ToolCall.objects.create(run=run, message_seq=2, tool_use_id="c1", **fields)
        self.assertIntegrity(lambda: ToolCall.objects.create(
            run=run, message_seq=2, tool_use_id="c1", **fields))
        # Providers reuse ids across messages, so the seq tells the calls apart.
        ToolCall.objects.create(run=run, message_seq=4, tool_use_id="c1", **fields)
        self.assertIntegrity(lambda: ToolCall.objects.create(
            run=run, message_seq=None, tool_use_id="c2", **fields))

    def test_skill_file_path_is_unique_per_skill(self):
        skill = Skill.objects.create(name="quote-help", description="d", body="b")
        SkillFile.objects.create(skill=skill, path="ref.md", content="x")
        self.assertIntegrity(lambda: SkillFile.objects.create(
            skill=skill, path="ref.md", content="y"))

    def test_names_are_unique(self):
        LLMConnection.objects.create(name="Local", provider="openai_compatible")
        self.assertIntegrity(lambda: LLMConnection.objects.create(
            name="Local", provider="openai_compatible"))
        ToolPolicy.objects.create(tool_name="tax_delete", rule="deny")
        self.assertIntegrity(lambda: ToolPolicy.objects.create(tool_name="tax_delete"))
        McpServer.objects.create(name="Files", slug="files")
        self.assertIntegrity(lambda: McpServer.objects.create(name="Files", slug="files2"))
        self.assertIntegrity(lambda: McpServer.objects.create(name="Other", slug="files"))

    def test_one_default_connection_and_it_is_enabled(self):
        LLMConnection.objects.create(name="A", is_default=True)
        LLMConnection.objects.create(name="B", is_default=False)
        self.assertIntegrity(lambda: LLMConnection.objects.create(name="C", is_default=True))
        self.assertIntegrity(lambda: LLMConnection.objects.create(
            name="D", is_default=True, enabled=False))

    def test_memory_owner_matches_scope(self):
        MemoryItem.objects.create(scope="user", owner=self.user, kind="fact", title="t")
        MemoryItem.objects.create(scope="workspace", owner=None, kind="fact", title="t")
        self.assertIntegrity(lambda: MemoryItem.objects.create(
            scope="user", owner=None, kind="fact", title="t"))
        self.assertIntegrity(lambda: MemoryItem.objects.create(
            scope="workspace", owner=self.user, kind="fact", title="t"))

    def test_settings_is_a_single_row_created_on_first_read(self):
        first = AgentSettings.load()
        self.assertEqual(first.pk, 1)
        self.assertEqual(first.default_permission_mode, "auto")
        self.assertEqual(first.memory_write_mode, "auto")
        self.assertEqual(first.search_backend, "duckduckgo")
        self.assertEqual(first.limits, {})
        self.assertEqual(AgentSettings.load().pk, 1)
        self.assertEqual(AgentSettings.objects.count(), 1)
        self.assertIntegrity(lambda: AgentSettings.objects.create(pk=2))


class DeletionTests(TestCase):
    def test_deleting_a_connection_keeps_its_conversations(self):
        user = get_user_model().objects.create_user("u")
        connection = LLMConnection.objects.create(name="A")
        conversation = Conversation.objects.create(owner=user, connection=connection)
        connection.delete()
        conversation.refresh_from_db()
        self.assertIsNone(conversation.connection)

    def test_conversation_cascades_to_messages_runs_calls_and_events(self):
        user = get_user_model().objects.create_user("u")
        conversation = Conversation.objects.create(owner=user)
        Message.objects.create(conversation=conversation, seq=1, role="user", content=[])
        run = Run.objects.create(conversation=conversation)
        ToolCall.objects.create(run=run, message_seq=2, tool_use_id="c1", name="tax_list",
                                source="erp", risk="read")
        RunEvent.objects.create(run=run, seq=1, type="run.status", payload={})
        memory = MemoryItem.objects.create(scope="user", owner=user, kind="fact", title="t",
                                           source="agent", source_conversation=conversation)
        conversation.delete()
        self.assertFalse(Message.objects.exists() or Run.objects.exists())
        self.assertFalse(ToolCall.objects.exists() or RunEvent.objects.exists())
        memory.refresh_from_db()
        self.assertIsNone(memory.source_conversation)


class FieldTests(TestCase):
    def test_run_tracks_active_time(self):
        run = Run.objects.create(conversation=Conversation.objects.create(
            owner=get_user_model().objects.create_user("a")))
        self.assertEqual((run.active_seconds, run.active_since), (0, None))

    def test_secret_hints_are_plain_fields(self):
        connection = LLMConnection.objects.create(name="H", api_key_hint="1234")
        self.assertEqual(connection.api_key_hint, "1234")
        server = McpServer.objects.create(name="S", slug="s", env_hints={"TOKEN": "abcd"},
                                          header_hints={"Authorization": "wxyz"})
        self.assertEqual((server.env_hints, server.header_hints),
                         ({"TOKEN": "abcd"}, {"Authorization": "wxyz"}))
        self.assertEqual(AgentSettings.load().search_key_hint, "")

    def test_connection_remembers_whether_its_model_can_call_tools(self):
        connection = LLMConnection.objects.create(name="T", default_model="m1")
        self.assertIsNone(connection.supports_tools())
        connection.last_check_ok = True
        connection.last_check_model = "m1"
        connection.last_check_supports_tools = False
        self.assertIs(connection.supports_tools(), False)
        self.assertIs(connection.supports_tools("m1"), False)
        self.assertIsNone(connection.supports_tools("m2"))  # tested with another model
        connection.last_check_supports_tools = True
        self.assertIs(connection.supports_tools(""), True)
