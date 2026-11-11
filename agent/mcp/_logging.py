"""Contain SDK diagnostics before any application handler sees server output."""
import contextvars
import logging
from contextlib import contextmanager
from agent.security.redact import get_logger, redact_record

logger = get_logger(__name__)
_session = contextvars.ContextVar("mcp_log_session", default=None)


class SdkFilter(logging.Filter):
    def filter(self, record):
        if "parse JSONRPC" in str(record.msg):
            state = _session.get()
            if state is not None:
                state[0] += 1
                if state[0] == 1:
                    logger.warning("MCP server sent an invalid JSON-RPC message; raw output omitted.")
            return False
        redact_record(record)
        return True


_filter = SdkFilter()


@contextmanager
def session_logs():
    # SDK modules are imported before this runs. Filters on parents do not filter children.
    for name in list(logging.Logger.manager.loggerDict):
        if name == "mcp" or name.startswith("mcp."):
            sdk_logger = logging.getLogger(name)
            if _filter not in sdk_logger.filters:
                sdk_logger.addFilter(_filter)
    state = [0]
    token = _session.set(state)
    try:
        yield
    finally:
        if state[0] > 1:
            logger.warning("MCP session received %s invalid JSON-RPC messages in total.", state[0])
        _session.reset(token)
