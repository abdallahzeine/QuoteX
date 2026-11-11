"""permissions.decide: mode, policy, grant, taint, memory mode and MCP server approval
(SPEC 8.5, 11.2). Table-driven. A SimpleTestCase, so any database access fails the test:
the decision is a pure function."""

from django.test import SimpleTestCase

from agent.models.choices import (DecisionSource, McpApproval, MemoryWriteMode,
                                  PermissionMode, PolicyRule)
from agent.runtime.permissions import Decision, PermissionResult, decide
from agent.tools.base import Risk, Tool, ToolResult

ALLOW, ASK, DENY = Decision.ALLOW, Decision.ASK, Decision.DENY
POLICY, TAINT, GRANT = DecisionSource.POLICY, DecisionSource.TAINT, DecisionSource.GRANT
MODE, SERVER = DecisionSource.MODE, DecisionSource.SERVER
MEMORY_MODE = DecisionSource.MEMORY_MODE


def _tool(name, risk, source):
    return Tool(name, f"The {name} tool.", {"type": "object"}, risk, source,
                lambda ctx, args: ToolResult("ok"))


READ = _tool("tax_list", Risk.READ, "erp")
WRITE = _tool("tax_create", Risk.WRITE, "erp")
DESTRUCTIVE = _tool("tax_delete", Risk.DESTRUCTIVE, "erp")
WEB = _tool("web_search", Risk.EXTERNAL, "web")
MCP = _tool("mcp__files__read", Risk.EXTERNAL, "mcp:files")
MEMORY_SAVE = _tool("memory_save", Risk.WRITE, "memory")
MEMORY_DELETE = _tool("memory_delete", Risk.WRITE, "memory")
MEMORY_SEARCH = _tool("memory_search", Risk.READ, "memory")


# (label, tool, mode, policy, grants, tainted, extra kwargs, decision, decided_by)
CASES = [
    # 1. A deny policy wins over everything, the taint rule included.
    ("deny beats full_auto and a grant", READ, "full_auto", "deny", {"tax_list"}, False, {},
     DENY, POLICY),
    ("deny beats taint", DESTRUCTIVE, "full_auto", "deny", (), True, {}, DENY, POLICY),
    ("deny beats memory auto", MEMORY_SAVE, "auto", "deny", (), False, {}, DENY, POLICY),
    # 2. Taint: destructive calls and memory writes ask, whatever mode, policy or grant.
    ("taint asks for destructive in full_auto", DESTRUCTIVE, "full_auto", None, (), True, {},
     ASK, TAINT),
    ("taint beats an allow policy", DESTRUCTIVE, "auto", "allow", (), True, {}, ASK, TAINT),
    ("taint beats a grant", DESTRUCTIVE, "full_auto", None, {"tax_delete"}, True, {},
     ASK, TAINT),
    ("taint asks for a memory write in memory auto", MEMORY_SAVE, "full_auto", None, (),
     True, {"memory_write_mode": "auto"}, ASK, TAINT),
    ("taint beats allow and grant for a memory write", MEMORY_DELETE, "auto", "allow",
     {"memory_delete"}, True, {}, ASK, TAINT),
    ("taint leaves writes to the mode", WRITE, "auto", None, (), True, {}, ALLOW, MODE),
    ("taint leaves reads to the mode", READ, "ask", None, (), True, {}, ALLOW, MODE),
    ("taint leaves memory reads alone", MEMORY_SEARCH, "auto", None, (), True,
     {"memory_write_mode": "ask"}, ALLOW, MODE),
    ("taint leaves MCP to the server", MCP, "auto", None, (), True,
     {"server_approval": "auto"}, ALLOW, SERVER),
    # 3. An ask or allow policy.
    ("ask policy on a read", READ, "full_auto", "ask", (), False, {}, ASK, POLICY),
    ("allow policy on a destructive", DESTRUCTIVE, "auto", "allow", (), False, {},
     ALLOW, POLICY),
    ("allow policy in ask mode", WRITE, "ask", "allow", (), False, {}, ALLOW, POLICY),
    ("ask policy beats a grant", WRITE, "full_auto", "ask", {"tax_create"}, False, {},
     ASK, POLICY),
    ("allow policy beats the server", MCP, "auto", "allow", (), False,
     {"server_approval": "ask"}, ALLOW, POLICY),
    ("ask policy beats memory auto", MEMORY_SAVE, "auto", "ask", (), False,
     {"memory_write_mode": "auto"}, ASK, POLICY),
    # 4. A grant on the conversation.
    ("grant allows a destructive in auto", DESTRUCTIVE, "auto", None, {"tax_delete"}, False,
     {}, ALLOW, GRANT),
    ("grant allows a write in ask", WRITE, "ask", None, ["tax_create"], False, {},
     ALLOW, GRANT),
    ("a grant for another tool does nothing", DESTRUCTIVE, "auto", None, {"tax_create"},
     False, {}, ASK, MODE),
    ("grant beats the server", MCP, "auto", None, {"mcp__files__read"}, False,
     {"server_approval": "ask"}, ALLOW, GRANT),
    ("grant beats memory ask", MEMORY_SAVE, "auto", None, {"memory_save"}, False,
     {"memory_write_mode": "ask"}, ALLOW, GRANT),
    # 5. Memory writes follow memory_write_mode, not the mode table.
    ("memory auto allows even in ask mode", MEMORY_SAVE, "ask", None, (), False,
     {"memory_write_mode": "auto"}, ALLOW, MEMORY_MODE),
    ("memory ask asks even in full_auto", MEMORY_DELETE, "full_auto", None, (), False,
     {"memory_write_mode": "ask"}, ASK, MEMORY_MODE),
    ("memory defaults to auto", MEMORY_SAVE, "ask", None, (), False, {}, ALLOW, MEMORY_MODE),
    ("memory search follows the mode table", MEMORY_SEARCH, "ask", None, (), False,
     {"memory_write_mode": "ask"}, ALLOW, MODE),
    # 6. MCP tools follow the server's approval setting.
    ("server auto", MCP, "ask", None, (), False, {"server_approval": "auto"}, ALLOW, SERVER),
    ("server ask in full_auto", MCP, "full_auto", None, (), False,
     {"server_approval": "ask"}, ASK, SERVER),
    ("no server setting asks", MCP, "full_auto", None, (), False, {}, ASK, SERVER),
    # 7. The mode table.
    ("ask/read", READ, "ask", None, (), False, {}, ALLOW, MODE),
    ("ask/write", WRITE, "ask", None, (), False, {}, ASK, MODE),
    ("ask/destructive", DESTRUCTIVE, "ask", None, (), False, {}, ASK, MODE),
    ("ask/external", WEB, "ask", None, (), False, {}, ALLOW, MODE),
    ("auto/read", READ, "auto", None, (), False, {}, ALLOW, MODE),
    ("auto/write", WRITE, "auto", None, (), False, {}, ALLOW, MODE),
    ("auto/destructive", DESTRUCTIVE, "auto", None, (), False, {}, ASK, MODE),
    ("auto/external", WEB, "auto", None, (), False, {}, ALLOW, MODE),
    ("full_auto/read", READ, "full_auto", None, (), False, {}, ALLOW, MODE),
    ("full_auto/write", WRITE, "full_auto", None, (), False, {}, ALLOW, MODE),
    ("full_auto/destructive", DESTRUCTIVE, "full_auto", None, (), False, {}, ALLOW, MODE),
    ("full_auto/external", WEB, "full_auto", None, (), False, {}, ALLOW, MODE),
]


class DecideTests(SimpleTestCase):
    def test_decision_table(self):
        for label, tool, mode, policy, grants, tainted, extra, decision, source in CASES:
            with self.subTest(label):
                result = decide(tool, mode, policy, grants, tainted, **extra)
                self.assertIsInstance(result, PermissionResult)
                self.assertEqual((result.decision, result.decided_by), (decision, source))
                self.assertIsInstance(result.reason, str)
                self.assertTrue(result.reason.strip(), "every decision explains itself")

    def test_enum_and_string_inputs_decide_alike(self):
        as_enums = decide(DESTRUCTIVE, PermissionMode.AUTO, PolicyRule.ALLOW, (), False)
        as_strings = decide(DESTRUCTIVE, "auto", "allow", (), False)
        self.assertEqual((as_enums.decision, as_enums.decided_by),
                         (as_strings.decision, as_strings.decided_by))
        mcp = decide(MCP, "auto", None, (), False, server_approval=McpApproval.AUTO)
        self.assertEqual(mcp.decision, ALLOW)
        memory = decide(MEMORY_SAVE, "auto", None, (), False,
                        memory_write_mode=MemoryWriteMode.ASK)
        self.assertEqual(memory.decision, ASK)

    def test_memory_writes_with_memory_off_are_denied(self):
        # The registry does not offer them; a call that names one anyway is refused.
        for tool in (MEMORY_SAVE, MEMORY_DELETE):
            with self.subTest(tool.name):
                result = decide(tool, "full_auto", None, (), False, memory_write_mode="off")
                self.assertEqual(result.decision, DENY)
