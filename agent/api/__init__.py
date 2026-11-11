"""HTTP adapter for SPEC 12.

SessionAuthentication and CSRF apply to every route. Workspace mutations require staff;
conversation/run queries always filter by owner, including for staff. Memory visibility
is own plus workspace; staff may edit workspace items, not another user's private items.

Lists of conversations, audit calls and memory use a 50-row page envelope. Messages use
an exclusive `after` sequence and `limit` (default 50, maximum 200); events use an exclusive
`after` cursor and return at most 500 entries. Cursor responses include `next_seq` and
`has_more`. Approval bodies are lists with decision `approve` or `deny`.

Later-phase service contracts are called as defined, without implementing those services:
MCP testing/session closure, skill listing/import/export/built-ins, and tool catalogue
availability. A contract still raising NotImplementedError yields JSON 501. Management
CRUD does not execute servers, skills or models. Editing/deleting MCP configuration
attempts session closure; an unimplemented hub has no sessions to close.
"""
