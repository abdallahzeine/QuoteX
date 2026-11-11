"""stdio and streamable HTTP connection parameters for an MCP server (SPEC 9.1, 9.4).
Contract stub.

Plain values only; ``mcp.hub`` turns them into SDK transports.
"""

import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Callable, Mapping

from agent.models import McpServer

# Windows: start stdio servers without a console window (0 elsewhere).
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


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


def resolve_command(command: str, *, which: Callable[[str], str | None] = shutil.which) -> str:
    """The executable's full path. Raises TransportError naming the program when it is
    missing ("npx was not found; install Node.js"), and refuses ``sys.executable`` when the
    app is frozen (it is QuoteX.exe, never a server). No shell is involved."""
    raise NotImplementedError


def server_params(server: McpServer) -> StdioParams | HttpParams:
    """Parameters for the row: stdio with the resolved command, ``args`` and
    ``env = {**get_default_environment(), **decrypted encrypted_env}`` (nothing else of the
    process environment is passed on); streamable_http with ``url`` (``http`` allowed for
    any host, since staff configure it and local servers are common), the decrypted
    ``encrypted_headers`` and ``timeout_s``. Raises TransportError, or crypto.DecryptionError."""
    raise NotImplementedError
