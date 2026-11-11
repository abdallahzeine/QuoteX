"""QuoteX AI agent module (docs/ai-agent/SPEC.md).

``__version__`` versions the module's own protocols (tool, provider, search backend,
memory store). ``REQUIRES_SERVICE_API`` is the ``backend.services.SERVICE_API_VERSION``
this module was written against; ``agent.tools.erp.compat`` checks it at start (SPEC 16.1).
"""

__version__ = "0.1.0"
REQUIRES_SERVICE_API = 1
