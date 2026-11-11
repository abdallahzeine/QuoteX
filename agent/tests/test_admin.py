"""Read-only admin for runs and tool calls (SPEC 4.1, 14 "Audit")."""

from django.contrib import admin
from django.test import RequestFactory, TestCase

from agent.models import Run, ToolCall
from agent.tests.support import make_run, make_staff_user


class AdminTests(TestCase):
    def test_runs_and_tool_calls_are_registered_read_only(self):
        request = RequestFactory().get("/admin/")
        request.user = make_staff_user(is_superuser=True)
        run = make_run()
        for model, obj in ((Run, run), (ToolCall, ToolCall.objects.create(
                run=run, message_seq=2, tool_use_id="c", name="tax_list", source="erp",
                risk="read"))):
            with self.subTest(model=model.__name__):
                model_admin = admin.site._registry[model]
                self.assertFalse(model_admin.has_add_permission(request))
                self.assertFalse(model_admin.has_change_permission(request, obj))
                self.assertFalse(model_admin.has_delete_permission(request, obj))
                self.assertTrue(model_admin.has_view_permission(request, obj))

    def test_changelists_render(self):
        self.client.force_login(make_staff_user(is_superuser=True))
        make_run()
        for url in ("/admin/agent/run/", "/admin/agent/toolcall/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
