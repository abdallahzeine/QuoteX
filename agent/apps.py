from django.apps import AppConfig


class AgentConfig(AppConfig):
    name = "agent"
    verbose_name = "AI agent"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # No database access here (SPEC 4.1). The service API check only compares two
        # integers; the import is local so that loading this module stays cheap.
        from agent.security import redact
        from agent.tools.erp import compat

        compat.check_service_api()
        redact.install()  # every agent.* log record is redacted (SPEC 14)
