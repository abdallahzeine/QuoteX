"""Read-only admin for runs and tool calls: the audit trail (SPEC 4.1, 14)."""

from django.contrib import admin

from agent.models import Run, ToolCall


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ToolCallInline(admin.TabularInline):
    model = ToolCall
    extra = 0
    fields = ("message_seq", "name", "risk", "status", "decided_by", "result_summary",
              "started_at")
    readonly_fields = fields
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Run)
class RunAdmin(ReadOnlyAdmin):
    list_display = ("id", "conversation", "status", "steps", "active_seconds", "tainted",
                    "created_at", "finished_at")
    list_filter = ("status", "tainted")
    search_fields = ("conversation__title", "conversation__owner__username")
    inlines = (ToolCallInline,)


@admin.register(ToolCall)
class ToolCallAdmin(ReadOnlyAdmin):
    list_display = ("id", "name", "source", "risk", "status", "decided_by", "run",
                    "created_at")
    list_filter = ("status", "risk", "source", "decided_by")
    search_fields = ("name", "tool_use_id", "result_summary")
