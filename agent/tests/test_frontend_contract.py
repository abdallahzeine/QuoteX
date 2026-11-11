"""Phase 9 additive HTTP contracts; no workers or external providers execute."""
from dataclasses import asdict
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from agent.api import payloads
from agent.llm import registry
from agent.models import Run, ToolCall
from agent.tests.support import make_user, make_conversation


class FrontendContractTests(TestCase):
    def setUp(self):
        recovery = patch('agent.runtime.executor.ensure_recovered')
        recovery.start()
        self.addCleanup(recovery.stop)
        self.user = make_user()
        self.staff = make_user(staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        # No encrypted credentials, provider registration, or .env key generation.
        self.conversation = make_conversation(self.user, connection=None)
        self.url = f'/api/agent/conversations/{self.conversation.pk}/'

    def test_provider_management_capability_is_boolean_and_preserves_metadata(self):
        for user in (self.user, self.staff):
            with self.subTest(staff=user.is_staff):
                self.client.force_authenticate(user)
                response = self.client.get('/api/agent/providers/')
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data['kinds'], list(registry.provider_kinds()))
                self.assertEqual(data['presets'], [asdict(p) for p in registry.PRESETS])
                self.assertEqual(data['fields'], ['name', 'provider', 'base_url', 'api_key', 'default_model', 'params'])
                self.assertIs(data.get('can_manage'), user.is_staff)

    def test_no_run_is_explicit_null(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('latest_run', response.json())
        self.assertIsNone(response.json()['latest_run'])

    def test_latest_uses_created_at_before_id_and_id_to_break_ties(self):
        older_id = Run.objects.create(conversation=self.conversation, status='completed')
        newer_id = Run.objects.create(conversation=self.conversation, status='failed')
        now = timezone.now()
        Run.objects.filter(pk=older_id.pk).update(created_at=now)
        Run.objects.filter(pk=newer_id.pk).update(created_at=now-timedelta(days=1))
        Run.objects.create(conversation=make_conversation(self.staff, connection=None), status='completed')
        for tied, expected_id in [(False, older_id.pk), (True, newer_id.pk)]:
            with self.subTest(tied=tied):
                if tied:
                    Run.objects.filter(pk=newer_id.pk).update(created_at=now)
                latest = self.client.get(self.url).json().get('latest_run')
                self.assertEqual(latest and latest['id'], expected_id)

    def test_latest_is_existing_run_payload_for_every_recoverable_status(self):
        for status in ('queued', 'running', 'awaiting_approval', 'failed', 'interrupted', 'completed', 'cancelled'):
            with self.subTest(status=status):
                run = Run.objects.create(conversation=self.conversation, status=status, steps=3,
                    usage={'input_tokens': 120, 'output_tokens': 20, 'cache_read_tokens': 40, 'cache_write_tokens': 0},
                    error='Provider unavailable' if status == 'failed' else '', tainted=True)
                call = ToolCall.objects.create(run=run, message_seq=2, tool_use_id='provider-call',
                    name='quote_delete', source='erp', risk='destructive', arguments={'quote_id': 9},
                    status='pending_approval', decision_reason='External content read')
                ToolCall.objects.create(run=run, message_seq=2, tool_use_id='finished', name='quote_get',
                    source='erp', risk='read', status='succeeded')
                response = self.client.get(self.url)
                expected = self.client.get(f'/api/agent/runs/{run.pk}/').json()
                # Cleanup before assertions: an expected red assertion must not leave
                # an active run that violates the next subtest's unique constraint.
                Run.objects.filter(pk=run.pk).update(status='completed')
                self.assertEqual(response.status_code, 200)
                # DRF encodes datetimes; compare the two HTTP contracts as well as core fields.
                latest = response.json().get('latest_run')
                self.assertEqual(latest, expected)
                self.assertEqual(latest['status'], status)
                self.assertEqual(latest['usage']['cache_read_tokens'], 40)
                self.assertEqual([c['id'] for c in latest['pending_approvals']], [call.pk])
                self.assertEqual(latest['pending_approvals'][0]['arguments'], {'quote_id': 9})
                self.assertEqual(set(latest), set(payloads.run(run)))

    def test_other_owner_is_404_even_for_staff_with_a_pending_run(self):
        Run.objects.create(conversation=self.conversation, status='awaiting_approval')
        for user in (make_user(), self.staff):
            with self.subTest(staff=user.is_staff):
                self.client.force_authenticate(user)
                response = self.client.get(self.url)
                self.assertEqual(response.status_code, 404)
                self.assertNotIn('latest_run', response.json())

    def test_anonymous_cannot_read_role_or_conversation(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/agent/providers/').status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)
