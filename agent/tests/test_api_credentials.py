"""Regression coverage for credentials in ordinary configuration surfaces."""
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from agent.tests import test_api
from agent.models import AgentSettings, McpServer

SECRET = 'opaque-private-config-12345'


@override_settings(AGENT={'ENCRYPTION_KEY': Fernet.generate_key().decode()})
class ConfigurationCredentialTests(TestCase):
    setUp = test_api.AgentHttpTests.setUp
    req = test_api.AgentHttpTests.req

    def test_connection_create_and_patch_reject_credentials(self):
        self.client.force_authenticate(self.other)
        cases = [
            {'base_url': 'https://example.test/v1?api_key='+SECRET},
            {'base_url': 'https://example.test/v1#access_token='+SECRET},
            {'params': {'extra': {'auth': {'value': SECRET}}}},
            {'params': {'extra': {'headers': {'X-Custom': SECRET}}}},
            {'params': {'extra': {'request_headers': {'X-Custom': SECRET}}}},
            {'params': {'extra': {'http_auth': {'value': SECRET}}}},
            {'params': {'extra': {'items': [{'name': 'Authorization', 'value': SECRET}]}}},
            {'params': {'extra': {'pairs': [['Authorization', SECRET]]}}},
            {'params': {'extra': {'endpoint': 'https://example.test/?token='+SECRET}}},
        ]
        for values in cases:
            for method, path, data in [
                ('post', 'connections/', {'name':'bad','provider':'openai_compatible','base_url':'https://example.test', **values}),
                ('patch', f'connections/{self.connection.pk}/', values),
            ]:
                with self.subTest(values=values, method=method):
                    response = self.req(method, path, data)
                    self.assertEqual(response.status_code, 400)
                    self.assertNotIn(SECRET, str(response.json()))
        self.assertEqual(self.req('patch', f'connections/{self.connection.pk}/',
            {'params': {'max_output_tokens':1024, 'context_window':32000, 'extra': {'top_p': .9, 'reasoning': {'effort': 'high'}}}}).status_code, 200)

    def test_mcp_and_search_reject_credentials(self):
        self.client.force_authenticate(self.other)
        row = McpServer.objects.create(name='safe', slug='safe', command='server')
        for values in [ {'args':['--api-key',SECRET]}, {'args':['--token='+SECRET]},
                        {'args':['--header','X-Custom: '+SECRET]},
                        {'args':['-H','X-Custom: '+SECRET]},
                        {'args':['-u','user:'+SECRET]},
                        {'args':['-uuser:'+SECRET]},
                        {'args':['-HX-Custom:'+SECRET]},
                        {'args':['--accessToken',SECRET]},
                        {'args':['https://example.test/?password='+SECRET]},
                        {'command':'server --password='+SECRET},
                        {'url':'https://example.test/?api_key='+SECRET}]:
            for method, path, data in [
                ('post','mcp-servers/',{'name':'bad','slug':'bad','command':'server', **values}),
                ('patch',f'mcp-servers/{row.pk}/',values)]:
                response = self.req(method,path,data)
                self.assertEqual(response.status_code,400)
                self.assertNotIn(SECRET,str(response.json()))
        self.assertEqual(self.req('patch', f'mcp-servers/{row.pk}/',
            {'args':['-u','-m','server.module','--port','8080','--verbose','document.txt']}).status_code,200)
        response = self.req('patch','settings/',{'search_base_url':'https://example.test/?key='+SECRET})
        self.assertEqual(response.status_code,400)
        self.assertNotIn(SECRET,str(response.json()))

    def test_existing_unsafe_configuration_is_hidden_without_mutating_storage(self):
        self.connection.base_url = 'https://example.test/?api_key='+SECRET
        self.connection.params = {'extra': {'auth': {'value': SECRET}, 'top_p': .9}}
        self.connection.save()
        row = McpServer.objects.create(name='old',slug='old',command='server',args=['--api-key',SECRET],
            url='https://example.test/?token='+SECRET)
        settings = AgentSettings.load()
        settings.search_base_url = 'https://example.test/?key='+SECRET
        settings.save()
        for path in ['connections/',f'connections/{self.connection.pk}/','mcp-servers/',f'mcp-servers/{row.pk}/','settings/']:
            self.assertNotIn(SECRET,str(self.req('get',path).json()))
        self.connection.refresh_from_db()
        row.refresh_from_db()
        self.assertIn(SECRET,self.connection.base_url)
        self.assertEqual(row.args,['--api-key',SECRET])
