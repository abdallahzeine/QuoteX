"""Numeric configuration must reject oversized JSON integers without a 500."""
from django.test import TestCase
from rest_framework.test import APIClient

from agent.conf import agent_conf
from agent.models import AgentSettings
from agent.tests.support import make_connection, make_user


class NumericConfigurationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(make_user(staff=True))
        self.connection = make_connection(base_url='http://127.0.0.1:1234/v1')

    def test_oversized_workspace_limits_return_400_without_saving(self):
        row = AgentSettings.load()
        original = row.limits
        for name in agent_conf.LIMITS:
            for value in (10**400, 2**31):
                with self.subTest(name=name, value=value):
                    response = self.client.patch('/api/agent/settings/',
                        {'limits': {name: value}}, format='json')
                    self.assertEqual(response.status_code, 400)
                    self.assertIn('limits', response.json())
                    row.refresh_from_db()
                    self.assertEqual(row.limits, original)

    def test_oversized_provider_numbers_return_400_without_saving(self):
        original = self.connection.params
        for name in ('max_output_tokens', 'context_window', 'temperature'):
            for value in (10**400, -(10**400), 2**31):
                with self.subTest(name=name, value=value):
                    response = self.client.patch(
                        f'/api/agent/connections/{self.connection.pk}/',
                        {'params': {name: value}}, format='json')
                    self.assertEqual(response.status_code, 400)
                    self.assertIn('params', response.json())
                    self.connection.refresh_from_db()
                    self.assertEqual(self.connection.params, original)

    def test_normal_numeric_options_still_save(self):
        response = self.client.patch('/api/agent/settings/',
            {'limits': {'max_steps': 100, 'model_timeout_s': 30.5}}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['limits']['max_steps'], 100)
        response = self.client.patch(
            f'/api/agent/connections/{self.connection.pk}/',
            {'params': {'temperature': 0, 'context_window': 32000}}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['params']['temperature'], 0)
