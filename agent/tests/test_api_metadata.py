"""Configured opaque keys must never escape through provider metadata."""
from dataclasses import dataclass, field
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from agent.tests import test_api
from agent.llm.base import ConnectionCheck, ModelInfo
from agent.security import crypto

SECRET = 'opaque-provider-secret-12345'


@dataclass
class RichModel:
    id: str
    label: str = ''
    metadata: dict = field(default_factory=dict)


@override_settings(AGENT={'ENCRYPTION_KEY': Fernet.generate_key().decode()})
class ProviderMetadataTests(TestCase):
    setUp = test_api.AgentHttpTests.setUp
    req = test_api.AgentHttpTests.req

    def configure(self):
        self.connection.encrypted_api_key = crypto.encrypt(SECRET)
        self.connection.save()
        self.client.force_authenticate(self.other)

    @patch('agent.api.connection_actions.registry.build_provider')
    def test_refresh_rejects_secret_identifiers_and_cleans_nested_metadata(self, build):
        self.configure()
        build.return_value.list_models.return_value = [ModelInfo(SECRET), RichModel('good',SECRET,
            {'name':SECRET, 'nested':[SECRET, {SECRET:SECRET}], 'input_tokens':42, 'enabled':True})]
        response = self.req('post',f'connections/{self.connection.pk}/models/refresh/',{})
        self.assertEqual(response.status_code,200)
        self.assertNotIn(SECRET,str(response.json()))
        self.assertEqual([m['id'] for m in response.json()],['good'])
        self.assertEqual(response.json()[0]['metadata']['input_tokens'],42)
        self.assertIs(response.json()[0]['metadata']['enabled'],True)
        self.connection.refresh_from_db()
        self.assertNotIn(SECRET,str(self.connection.models_cache))
        self.client.force_authenticate(self.user)
        self.assertNotIn(SECRET,str(self.req('get','connections/').json()))

    @patch('agent.api.connection_actions.registry.build_provider')
    def test_check_cleans_model_and_preserves_valid_fields(self, build):
        self.configure()
        build.return_value.check.return_value = ConnectionCheck(True,SECRET,True,SECRET,latency_ms=31)
        response = self.req('post',f'connections/{self.connection.pk}/test/',{})
        self.assertNotIn(SECRET,str(response.json()))
        self.assertEqual(response.json()['model'],'')
        self.assertEqual(response.json()['latency_ms'],31)
        self.connection.refresh_from_db()
        self.assertNotIn(SECRET,self.connection.last_check_model)
        build.return_value.check.return_value = ConnectionCheck(True,'fine',True,'good',latency_ms=32)
        response = self.req('post',f'connections/{self.connection.pk}/test/',{})
        self.assertEqual(response.json(),{'ok':True,'message':'fine','supports_tools':True,'model':'good','latency_ms':32})

    def test_legacy_metadata_and_decryption_failure_are_safe_on_reads(self):
        self.configure()
        self.connection.models_cache = [{'id':SECRET}, {'id':'good','label':SECRET}]
        self.connection.last_check_message = SECRET
        self.connection.last_check_model = SECRET
        self.connection.save()
        self.client.force_authenticate(self.user)
        self.assertNotIn(SECRET,str(self.req('get','connections/').json()))
        self.connection.encrypted_api_key = 'invalid-ciphertext-not-for-response'
        self.connection.save()
        for path in ['connections/',f'connections/{self.connection.pk}/']:
            response = self.req('get',path)
            self.assertEqual(response.status_code,200)
            self.assertNotIn(SECRET,str(response.json()))
            self.assertNotIn(self.connection.encrypted_api_key,str(response.json()))
        self.client.force_authenticate(self.other)
        with patch('agent.api.connection_actions.registry.build_provider') as build:
            response = self.req('post',f'connections/{self.connection.pk}/models/refresh/',{})
        self.assertEqual(response.status_code,502)
        self.assertIn('re-enter',str(response.json()))
        build.assert_not_called()
