"""HTTP acceptance tests: sessions, boundaries and persisted run controls."""
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from agent.models import Conversation, LLMConnection, MemoryItem, Run, RunEvent, ToolCall
from agent.tests.support import make_user, make_connection, make_conversation, add_message, stand_in_for_later_phases


@override_settings(AGENT={'ENCRYPTION_KEY': Fernet.generate_key().decode()})
class AgentHttpTests(TestCase):
    def setUp(self):
        stand_in_for_later_phases(self)
        self.user = make_user()
        self.other = make_user(staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.connection = make_connection(provider='openai_compatible', base_url='http://127.0.0.1:1234/v1')
        self.conversation = make_conversation(self.user, connection=self.connection)
        # Complete process startup before tests manufacture live worker state.
        from agent.runtime.executor import ensure_recovered
        ensure_recovered()
        self.base = '/api/agent/'

    def req(self, method, path, data=None):
        return getattr(self.client, method)(self.base + path, data, format='json')

    def test_anonymous_routes_require_session(self):
        self.client.force_authenticate(None)
        for path in ['providers/', 'connections/', 'settings/', 'tools/', 'conversations/',
                     'tool-calls/', 'mcp-servers/', 'skills/', 'memory/']:
            with self.subTest(path=path):
                self.assertEqual(self.req('get', path).status_code, 403)

    def test_session_csrf(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.assertEqual(self.req('get', 'providers/').status_code, 200)
        self.assertEqual(self.req('post', 'conversations/', {}).status_code, 403)
        from django.middleware.csrf import _get_new_csrf_string
        token = _get_new_csrf_string()
        self.client.cookies['csrftoken'] = token
        response = self.client.post(self.base+'conversations/', {}, format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)

    def test_staff_write_boundaries(self):
        for method, path, data in [('post','connections/',{}), ('patch','settings/',{}),
            ('put','tools/policy/',[]), ('post','mcp-servers/',{}), ('post','skills/',{}),
            ('post',f'connections/{self.connection.pk}/test/',{})]:
            with self.subTest(path=path):
                self.assertEqual(self.req(method,path,data).status_code,403)
        # Anyone signed in may fetch the model list the chat's model picker shows.
        self.assertNotEqual(self.req('post',f'connections/{self.connection.pk}/models/refresh/',{}).status_code,403)

    def test_other_owner_is_hidden_even_from_staff(self):
        self.client.force_authenticate(self.other)
        run = Run.objects.create(conversation=self.conversation)
        for method,path,data in [('get',f'conversations/{self.conversation.pk}/',None),
            ('patch',f'conversations/{self.conversation.pk}/',{'title':'stolen'}),
            ('delete',f'conversations/{self.conversation.pk}/',None),
            ('post',f'conversations/{self.conversation.pk}/messages/',{'text':'x'}),
            ('get',f'runs/{run.pk}/',None),('get',f'runs/{run.pk}/events/',None),
            ('post',f'runs/{run.pk}/cancel/',{}),('post',f'runs/{run.pk}/resume/',{}),
            ('post',f'runs/{run.pk}/approvals/',[])]:
            with self.subTest(path=path):
                self.assertEqual(self.req(method,path,data).status_code,404)
        self.assertEqual(self.req('get','conversations/').json()['count'],0)

    def test_conversation_defaults_and_patch(self):
        self.connection.is_default=True; self.connection.save()
        response=self.req('post','conversations/',{})
        self.assertEqual(response.status_code,201)
        row=Conversation.objects.get(pk=response.json()['id'])
        self.assertEqual(row.connection,self.connection)
        self.assertEqual(row.owner,self.user)
        path=f'conversations/{row.pk}/'
        self.assertEqual(self.req('patch',path,{'title':'new','archived':True}).status_code,200)
        self.assertEqual(self.req('get','conversations/?archived=true&search=new').json()['count'],1)
        self.assertEqual(self.req('patch',path,{'permission_mode':'bogus'}).status_code,400)
        self.assertEqual(self.req('patch',path,{'owner':self.other.pk}).status_code,400)
        self.assertEqual(self.req('delete',path).status_code,204)

    @patch('agent.runtime.executor.submit')
    def test_messages_conflict_and_poll(self, submit):
        path=f'conversations/{self.conversation.pk}/messages/'
        for body in [{'text':'  '},{'text':[]},[],{'text':123}]:
            self.assertEqual(self.req('post',path,body).status_code,400)
        with self.captureOnCommitCallbacks(execute=True):
            response=self.req('post',path,{'text':'hello'})
        self.assertEqual(response.status_code,202)
        run=Run.objects.get(pk=response.json()['id'])
        submit.assert_called_once_with(run.pk)
        self.assertEqual(self.req('post',path,{'text':'second'}).status_code,409)
        self.assertEqual(self.conversation.messages.count(),1)
        for seq in [1,2]: RunEvent.objects.create(run=run,seq=seq,type='run.status',payload={'v':1,'status':'queued'})
        poll=self.req('get',f'runs/{run.pk}/events/?after=1').json()
        self.assertEqual([e['seq'] for e in poll['events']],[2])
        self.assertEqual(poll['status'],'queued')
        self.assertEqual(self.req('get',f'runs/{run.pk}/events/?after=no').status_code,400)
        self.assertEqual(self.req('get',path+'?after=0').json()['results'][0]['content'][0]['text'],'hello')

    def test_unusable_connection(self):
        self.connection.enabled=False; self.connection.save()
        self.assertEqual(self.req('post',f'conversations/{self.conversation.pk}/messages/',{'text':'x'}).status_code,409)

    @patch('agent.runtime.executor.submit')
    def test_cancel_resume_and_approval_validation(self, submit):
        run=Run.objects.create(conversation=self.conversation,status='awaiting_approval')
        call=ToolCall.objects.create(run=run,message_seq=1,tool_use_id='t',name='tax_delete',source='erp',risk='destructive',status='pending_approval')
        path=f'runs/{run.pk}/'
        for decisions in [{},[{'tool_call_id':call.pk,'decision':'maybe'}],
                          [{'tool_call_id':call.pk,'decision':'approve','remember':'maybe'}]]:
            self.assertEqual(self.req('post',path+'approvals/',decisions).status_code,400)
        self.assertEqual(len(self.req('get',path).json()['pending_approvals']),1)
        self.assertEqual(self.req('post',path+'cancel/',{}).json()['status'],'cancelled')
        self.assertEqual(self.req('post',path+'cancel/',{}).status_code,200)
        self.assertEqual(self.req('post',path+'resume/',{}).status_code,409)
        run.status='interrupted'; run.save()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.req('post',path+'resume/',{}).json()['status'],'queued')
        submit.assert_called_once_with(run.pk)

    def test_connection_crud_encryption_and_default(self):
        self.client.force_authenticate(self.other)
        data={'name':'local','provider':'openai_compatible','base_url':'http://127.0.0.1:1234/v1',
              'default_model':'local-model','api_key':'private-value-12345','is_default':True}
        response=self.req('post','connections/',data)
        self.assertEqual(response.status_code,201)
        row=LLMConnection.objects.get(pk=response.json()['id'])
        self.assertNotIn(data['api_key'],str(response.json()))
        self.assertTrue(response.json()['has_api_key'])
        self.assertNotEqual(row.encrypted_api_key,data['api_key'])
        path=f'connections/{row.pk}/'
        self.assertEqual(self.req('patch',path,{'api_key':''}).json()['has_api_key'],False)
        self.assertEqual(self.req('patch',path,{'params':[]}).status_code,400)
        self.assertEqual(self.req('patch',path,{'base_url':'file:///tmp/a'}).status_code,400)
        self.assertEqual(self.req('post','connections/',{**data,'name':'second'}).status_code,201)
        row.refresh_from_db(); self.assertFalse(row.is_default)
        self.assertEqual(self.req('delete',path).status_code,204)

    def test_memory_visibility_and_workspace_permissions(self):
        own=MemoryItem.objects.create(owner=self.user,title='mine')
        private=MemoryItem.objects.create(owner=self.other,title='private')
        shared=MemoryItem.objects.create(scope='workspace',title='shared')
        ids={r['id'] for r in self.req('get','memory/').json()['results']}
        self.assertEqual(ids,{own.pk,shared.pk})
        self.assertEqual(self.req('patch',f'memory/{private.pk}/',{'title':'x'}).status_code,404)
        self.assertEqual(self.req('patch',f'memory/{shared.pk}/',{'title':'x'}).status_code,403)
        self.assertEqual(self.req('post','memory/',{'scope':'workspace','title':'x'}).status_code,403)
        self.assertEqual(self.req('post','memory/',{'title':'x','content':'api_key=top-secret-value'}).status_code,400)
        self.assertEqual(self.req('delete','memory/?scope=user').status_code,204)
        self.assertTrue(MemoryItem.objects.filter(pk=private.pk).exists())
        self.assertTrue(MemoryItem.objects.filter(pk=shared.pk).exists())

    def test_mcp_skills_and_settings_crud(self):
        self.client.force_authenticate(self.other)
        response=self.req('post','mcp-servers/',{'name':'test','slug':'test','transport':'stdio','command':'fake',
                         'env':{'LOCAL_SECRET':'private-value-12345'},'headers':{'Authorization':'hidden-token'}})
        self.assertEqual(response.status_code,201)
        self.assertNotIn('private-value-12345',str(response.json()))
        self.assertNotIn('hidden-token',str(response.json()))
        self.assertTrue(response.json()['has_env'])
        self.assertEqual(self.req('patch','settings/',{'search_key':'private-value-12345'}).json()['has_search_key'],True)
        self.assertEqual(self.req('patch','settings/',{'limits':{'max_steps':-1}}).status_code,400)
        response=self.req('post','skills/',{'name':'test-skill','description':'test','body':'instructions'})
        self.assertEqual(response.status_code,201)
        self.assertEqual(self.req('delete',f"skills/{response.json()['id']}/").status_code,204)

    def test_policy_atomic_validation(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.req('put','tools/policy/',[{'tool_name':'tax_list','rule':'deny'}]).status_code,200)
        tools=self.req('get','tools/').json()
        entry=next(t for t in tools if t['name']=='tax_list')
        self.assertFalse(entry['available'])
        self.assertEqual(entry['policy'],'deny')
        self.assertEqual(self.req('put','tools/policy/',[{'tool_name':'tax_list','rule':'bad'}]).status_code,400)
