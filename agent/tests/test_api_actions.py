"""Action endpoints call their public contracts; later-phase facilities are mocked."""
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from agent.tests import test_api
from agent.tests.support import add_message, make_conversation
from agent.llm.types import ToolUseBlock
from agent.llm.base import ConnectionCheck, ModelInfo, ProviderError
from agent.models import MemoryItem, McpServer, Run, Skill, ToolCall
from agent.mcp.hub import RefreshResult
from agent.skills.registry import SkillInfo


@override_settings(AGENT={"ENCRYPTION_KEY": Fernet.generate_key().decode()})
class AgentActionsTests(TestCase):
    setUp = test_api.AgentHttpTests.setUp
    req = test_api.AgentHttpTests.req

    def test_approval_records_decision_and_grant(self):
        run=Run.objects.create(conversation=self.conversation,status='awaiting_approval')
        add_message(self.conversation,'assistant',[ToolUseBlock('t','tax_delete',{'tax_id':1})])
        call=ToolCall.objects.create(run=run,message_seq=1,tool_use_id='t',name='tax_delete',source='erp',risk='destructive',status='pending_approval')
        with patch('agent.runtime.executor.submit') as submit, self.captureOnCommitCallbacks(execute=True):
            response=self.req('post',f'runs/{run.pk}/approvals/',[{'tool_call_id':call.pk,'decision':'approve','remember':True}])
        self.assertEqual(response.status_code,200)
        call.refresh_from_db(); self.assertEqual(call.status,'approved')
        self.conversation.refresh_from_db(); self.assertIn('tax_delete',self.conversation.grants)
        submit.assert_called_once_with(run.pk)

    def test_foreign_approval_batch_is_atomic(self):
        run=Run.objects.create(conversation=self.conversation,status='awaiting_approval')
        call=ToolCall.objects.create(run=run,message_seq=1,tool_use_id='t',name='tax_delete',source='erp',risk='destructive',status='pending_approval')
        response=self.req('post',f'runs/{run.pk}/approvals/',[
            {'tool_call_id':call.pk,'decision':'approve'}, {'tool_call_id':call.pk+100,'decision':'deny'}])
        self.assertEqual(response.status_code,400)
        call.refresh_from_db(); self.assertEqual(call.status,'pending_approval')

    def test_audit_scope_and_filters(self):
        mine=Run.objects.create(conversation=self.conversation)
        other=Run.objects.create(conversation=make_conversation(self.other))
        for run in (mine,other):
            ToolCall.objects.create(run=run,message_seq=1,tool_use_id='t',name='tax_list',risk='read',source='erp')
        self.assertEqual(self.req('get','tool-calls/').json()['count'],1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.req('get','tool-calls/').json()['count'],2)
        self.assertEqual(self.req('get',f'tool-calls/?run={mine.pk}').json()['count'],1)

    @patch('agent.api.connection_actions.registry.build_provider')
    def test_provider_actions_and_exact_secret_redaction(self, build):
        self.client.force_authenticate(self.other)
        self.req('patch',f'connections/{self.connection.pk}/',{'api_key':'opaque-private-12345'})
        build.return_value.check.return_value=ConnectionCheck(True,'opaque-private-12345 found',False,'fake-model')
        response=self.req('post',f'connections/{self.connection.pk}/test/',{})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('opaque-private-12345',str(response.json()))
        self.connection.refresh_from_db()
        self.assertFalse(self.connection.last_check_supports_tools)
        self.assertNotIn('opaque-private-12345',self.connection.last_check_message)
        build.return_value.list_models.return_value=[ModelInfo('local')]
        response=self.req('post',f'connections/{self.connection.pk}/models/refresh/',{})
        self.assertEqual(response.json()[0]['id'],'local')
        build.return_value.list_models.side_effect=ProviderError('auth','opaque-private-12345 failed')
        response=self.req('post',f'connections/{self.connection.pk}/models/refresh/',{})
        self.assertEqual(response.status_code,502)
        self.assertNotIn('opaque-private-12345',str(response.json()))

    @patch('agent.api.views_mcp.hub.get_hub')
    def test_mcp_management_lifecycle_contract(self, get_hub):
        self.client.force_authenticate(self.other)
        response=self.req('post','mcp-servers/',{'name':'remote','slug':'remote','transport':'streamable_http','url':'http://example.test/mcp'})
        self.assertEqual(response.status_code,201)
        pk=response.json()['id']
        get_hub.return_value.refresh.return_value=RefreshResult(True,2)
        self.assertEqual(self.req('post',f'mcp-servers/{pk}/test/',{}).json()['tool_count'],2)
        self.assertEqual(self.req('patch',f'mcp-servers/{pk}/',{'enabled':False}).status_code,200)
        self.assertEqual(get_hub.return_value.close.call_count,1)
        self.assertEqual(self.req('delete',f'mcp-servers/{pk}/').status_code,204)
        self.assertEqual(get_hub.return_value.close.call_count,2)

    @patch('agent.api.views_skills.registry.list_skills')
    @patch('agent.api.views_skills.registry.builtin_skills')
    @patch('agent.api.views_skills.importer.export_zip')
    @patch('agent.api.views_skills.importer.save_bundle')
    @patch('agent.api.views_skills.importer.read_upload')
    def test_skill_actions_delegate_contracts(self, read, save, export, builtins, listing):
        self.client.force_authenticate(self.other)
        skill=Skill.objects.create(name='sample',description='sample')
        listing.return_value=[SkillInfo('sample','sample','stored',True,skill_id=skill.pk)]
        self.assertEqual(self.req('get','skills/').json()[0]['name'],'sample')
        save.return_value=skill
        response=self.client.post(self.base+'skills/import/',{'file':SimpleUploadedFile('SKILL.md',b'sample')},format='multipart')
        self.assertEqual(response.status_code,201)
        read.assert_called_once_with('SKILL.md',b'sample')
        export.return_value=b'zip-bytes'
        response=self.req('get',f'skills/{skill.pk}/export/')
        self.assertEqual(response.content,b'zip-bytes')
        self.assertEqual(response['Content-Type'],'application/zip')
        builtins.return_value=[SkillInfo('builtin','sample','builtin',True)]
        self.assertEqual(self.req('patch','skills/builtin/builtin/',{'enabled':False}).status_code,200)

    def test_mcp_unavailable_and_phase6_skills_available(self):
        self.client.force_authenticate(self.other)
        row=McpServer.objects.create(name='test',slug='test',command='fake')
        self.assertEqual(self.req('post',f'mcp-servers/{row.pk}/test/',{}).status_code,501)
        response=self.req('get','skills/')
        self.assertEqual(response.status_code,200)
        self.assertTrue({'quote-to-cash','catalogue-maintenance'}
                        <= {s['name'] for s in response.json()})  # more built-ins may ship
        self.assertTrue(all(s['source']=='builtin' for s in response.json()))
        self.assertTrue(all('body' not in s for s in response.json()))

    def test_skill_file_validation_and_preservation(self):
        self.client.force_authenticate(self.other)
        response=self.req('post','skills/',{'name':'sample','description':'sample','files':[{'path':'ref.md','content':'text'}]})
        self.assertEqual(response.status_code,201)
        path=f"skills/{response.json()['id']}/"
        for bad in ['../x','/x','C:/x','a\\b','SKILL.md']:
            self.assertEqual(self.req('patch',path,{'files':[{'path':bad,'content':'x'}]}).status_code,400)
        self.assertEqual(self.req('patch',path,{'description':'changed'}).json()['files'][0]['content'],'text')

    def test_usage_counts_survive_redaction(self):
        from agent.models import RunEvent
        run=Run.objects.create(conversation=self.conversation,usage={'input_tokens':12,'output_tokens':3},error='api_key=secret-example')
        RunEvent.objects.create(run=run,seq=1,type='message.end',payload={'v':1,'usage':{'input_tokens':12,'output_tokens':3}})
        response=self.req('get',f'runs/{run.pk}/').json()
        self.assertEqual(response['usage'],{'input_tokens':12,'output_tokens':3})
        self.assertNotIn('secret-example',response['error'])
        event=self.req('get',f'runs/{run.pk}/events/').json()['events'][0]
        self.assertEqual(event['payload']['usage']['input_tokens'],12)
