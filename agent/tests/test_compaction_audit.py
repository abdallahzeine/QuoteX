"""Phase 8 gap: actual admin detail HTTP responses protect persisted audit records."""
from django.test import TestCase

from agent.models import Run, ToolCall
from agent.tests.support import make_run, make_staff_user


class AuditDetailTests(TestCase):
    def setUp(self):
        self.client.force_login(make_staff_user(is_superuser=True))
        self.run = make_run()
        self.call = ToolCall.objects.create(run=self.run, message_seq=2, tool_use_id='audit',
            name='tax_create', source='erp', risk='write', status='succeeded',
            arguments={'name': 'VAT', 'rate': '.15'}, result={'id': 917},
            result_summary='Created VAT', refs=[{'kind': 'tax', 'id': 917}])

    def test_audit_detail_pages_render_read_only_fields(self):
        for kind, obj, visible in (('run', self.run, 'queued'),
                                    ('toolcall', self.call, 'Created VAT')):
            with self.subTest(kind=kind):
                response = self.client.get(f'/admin/agent/{kind}/{obj.pk}/change/')
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, visible)
                self.assertNotContains(response, 'name="_save"')
                self.assertNotContains(response, 'class="deletelink"')

    def test_admin_detail_posts_and_delete_cannot_change_audit(self):
        for model, kind, obj in ((Run, 'run', self.run), (ToolCall, 'toolcall', self.call)):
            before = model.objects.values().get(pk=obj.pk)
            for action in ('change', 'delete'):
                with self.subTest(kind=kind, action=action):
                    response = self.client.post(f'/admin/agent/{kind}/{obj.pk}/{action}/',
                                                {'status': 'failed', 'result_summary': 'forged',
                                                 'post': 'yes', '_save': 'Save'})
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(model.objects.values().get(pk=obj.pk), before)
