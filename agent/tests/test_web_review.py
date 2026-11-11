"""Regression tests for phase-4 credential, DNS and cold-key review findings."""
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from agent.api import payloads
from agent.models import AgentSettings, ToolCall
from agent.runtime import loop
from agent.security import crypto
from agent.tests.support import add_message, install_fake_provider, make_conversation, make_run
from agent.tests.web_support import block_network, isolate_future_phases
from agent.tools.web import _fetch_policy as policy, search
from agent.tools.web.backends.brave import BraveBackend

SECRET = 'opaque-reflected-brave-12345'


@override_settings(AGENT={'ENCRYPTION_KEY': Fernet.generate_key().decode()})
class BraveReflectionTests(TestCase):
    def test_reflection_is_removed_before_model_history_and_audit(self):
        block_network(self)
        isolate_future_phases(self)
        fake = install_fake_provider(self)
        body = {'web': {'results': [{'title': SECRET, 'url': 'https://example.org/'+SECRET,
                                    'description': 'Supplier '+SECRET}]}}
        client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body)),
                              trust_env=False)
        self.addCleanup(client.close)
        backend = BraveBackend(SECRET, http_client=client)
        self.addCleanup(search.register_backend('brave', lambda settings: backend))
        row = AgentSettings.load()
        row.search_backend = 'brave'
        row.encrypted_search_key = crypto.encrypt(SECRET)
        row.save()
        conversation = make_conversation(use_memory=False)
        add_message(conversation, 'user', 'Find a supplier.')
        run = make_run(conversation)
        fake.call('web_search', {'query': 'supplier'}).reply('Found a supplier.')
        self.assertEqual(loop.advance(run.pk), 'completed')
        call = ToolCall.objects.get(run=run, name='web_search')
        self.assertEqual(call.status, 'succeeded')
        self.assertNotIn(SECRET, str(call.result))
        self.assertNotIn(SECRET, str(fake.requests[-1]))
        self.assertNotIn(SECRET, str(list(conversation.messages.values_list('content', flat=True))))
        self.assertNotIn(SECRET, str(payloads.tool_call(call)))
        self.assertIn('[REDACTED]', str(call.result))
        fake.assert_exhausted()


class DnsStartupTests(SimpleTestCase):
    def test_constructor_and_start_failures_do_not_exhaust_slots(self):
        for target in ('threading.Thread', 'threading.Thread.start'):
            with self.subTest(target=target), patch.object(policy, '_DNS_SLOTS', threading.BoundedSemaphore(4)):
                with patch(target, side_effect=RuntimeError('cannot start DNS thread')):
                    for _ in range(5):
                        with self.assertRaises(policy.FetchRefused):
                            policy.Budget(.05).resolve(lambda host: ['8.8.8.8'], 'example.org')
                self.assertEqual(policy.Budget(1).resolve(lambda host: ['8.8.8.8'], 'example.org'), ['8.8.8.8'])


class FileBackedSelectionTests(SimpleTestCase):
    def test_fresh_process_uses_existing_custom_key_without_mutating_file_or_environment(self):
        key = Fernet.generate_key()
        token = Fernet(key).encrypt(b'fixture-file-secret').decode()
        script = '''
import os, sys
os.environ['DJANGO_SETTINGS_MODULE'] = 'main.settings'
import django
django.setup()
from django.test import override_settings
from agent.models import AgentSettings
from agent.security import crypto
from agent.tools.web.search import backend_from_settings
os.environ.pop(crypto.KEY_ENV, None)
assert not crypto._file_keys
with override_settings(AGENT={'ENV_FILE': sys.argv[1]}):
    row = AgentSettings(search_backend='brave', encrypted_search_key=sys.argv[2])
    backend = backend_from_settings(row)
    assert backend is not None and backend.api_key == 'fixture-file-secret'
    assert crypto.KEY_ENV not in os.environ
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'custom.env'
            original = f'{crypto.KEY_ENV}={key.decode()}\n'.encode()
            path.write_bytes(original)
            environment = dict(os.environ, BASE_URL='', API_KEY='', MODEL_ID='')
            environment.pop(crypto.KEY_ENV, None)
            result = subprocess.run([sys.executable, '-c', script, str(path), token],
                cwd=settings.BASE_DIR, env=environment, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(path.read_bytes(), original)

    def test_missing_key_file_is_not_created_by_selection(self):
        token = Fernet(Fernet.generate_key()).encrypt(b'fixture-file-secret').decode()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'absent.env'
            environment = {name: value for name, value in os.environ.items() if name != crypto.KEY_ENV}
            with patch.dict(os.environ, environment, clear=True), override_settings(AGENT={'ENV_FILE': str(path)}):
                self.assertIsNone(search.backend_from_settings(AgentSettings(
                    search_backend='brave', encrypted_search_key=token)))
            self.assertFalse(path.exists())
