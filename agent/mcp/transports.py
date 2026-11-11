"""stdio and streamable HTTP connection parameters for an MCP server (SPEC 9.1, 9.4).

Plain values only; ``mcp.hub`` turns them into SDK transports.
"""

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Callable, Mapping
from urllib.parse import urlsplit

from agent.models import McpServer
from agent.security import crypto

# Windows: start stdio servers without a console window (0 elsewhere). The SDK passes this
# flag to the process itself; the value is carried here so the contract names it.
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Guard against accidental shell lines, not a security boundary: staff may run shells.
SHELL_SYNTAX = ("&", "|", ";", "<", ">", "`", "$(", "\n", "\r")
_INSTALL_HINTS = {"npx": " Install Node.js.", "npm": " Install Node.js.", "node": " Install Node.js.",
                  "uvx": " Install uv.", "uv": " Install uv."}


class TransportError(Exception):
    """The server cannot be started or reached as configured; the message says why."""


@dataclass(frozen=True)
class StdioParams:
    command: str  # absolute path, resolved with shutil.which
    args: tuple[str, ...] = ()
    # The child's whole environment: the server's decrypted variables merged over
    # ``mcp.client.stdio.get_default_environment()`` (PATH, SYSTEMROOT and the like). Never
    # over ``os.environ``, which holds AGENT_ENCRYPTION_KEY and everything in ``.env``.
    env: Mapping[str, str] = field(default_factory=dict)
    creationflags: int = CREATE_NO_WINDOW


@dataclass(frozen=True)
class HttpParams:
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)  # decrypted
    timeout_s: float = 60.0


def has_shell_syntax(command: str) -> bool:
    """Whether ``command`` contains syntax commonly pasted from a shell line."""
    return any(token in command for token in SHELL_SYNTAX)


def _is_this_program(path: str) -> bool:
    def same(value: str) -> str:
        return os.path.normcase(os.path.realpath(value))

    return same(path) == same(sys.executable)


def resolve_command(command: str, *, which: Callable[[str], str | None] = shutil.which) -> str:
    """The executable's full path. Raises TransportError naming the program when it is
    missing ("npx was not found; install Node.js"), and refuses ``sys.executable`` when the
    app is frozen (it is QuoteX.exe, never a server). Staff may explicitly select cmd or powershell."""
    command = command.strip()
    if not command:
        raise TransportError("The server has no command to start.")
    path = which(command)
    if not path:
        hint = _INSTALL_HINTS.get(command.lower(), "")
        raise TransportError(f"{command} was not found.{hint}")
    if getattr(sys, "frozen", False) and _is_this_program(path):
        raise TransportError("The QuoteX application cannot start an MCP server itself; "
                             "name a separate program.")
    return os.path.abspath(path)


def _stdio_params(server: McpServer) -> StdioParams:
    from mcp.client.stdio import get_default_environment

    if has_shell_syntax(server.command):
        raise TransportError("The command must be a program name or path, not a shell line; "
                             "put its arguments in the argument list.")
    command = resolve_command(server.command)
    args = tuple(str(arg) for arg in server.args or ())
    if command.lower().endswith((".cmd", ".bat")) and any(
            char in arg for arg in args for char in '&|<>^%"\r\n'):
        raise TransportError("Batch-file arguments cannot contain shell expansion characters.")
    env = {**get_default_environment(), **crypto.decrypt_json(server.encrypted_env)}
    return StdioParams(command, args, env)


def _http_params(server: McpServer) -> HttpParams:
    try:
        parts = urlsplit((server.url or "").strip())
        usable = parts.scheme in ("http", "https") and bool(parts.hostname)
        parts.port  # noqa: B018 (a malformed port raises)
    except ValueError:
        usable = False
    if not usable:
        raise TransportError("The server URL must be an http:// or https:// address.")
    return HttpParams(server.url.strip(), crypto.decrypt_json(server.encrypted_headers),
                      float(server.timeout_s))


def server_params(server: McpServer) -> StdioParams | HttpParams:
    """Parameters for the row: stdio with the resolved command, ``args`` and
    ``env = {**get_default_environment(), **decrypted encrypted_env}`` (nothing else of the
    process environment is passed on); streamable_http with ``url`` (``http`` allowed for
    any host, since staff configure it and local servers are common), the decrypted
    ``encrypted_headers`` and ``timeout_s``. Raises TransportError, or crypto.DecryptionError.
    Shell syntax in the command is refused as a guard against mistakes, not a security
    boundary. Staff can still select cmd or powershell explicitly."""
    if server.transport == "stdio":
        return _stdio_params(server)
    if server.transport == "streamable_http":
        return _http_params(server)
    raise TransportError("The server has an unknown transport.")
