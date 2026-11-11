"""Real skill context, catalogue and dispatch with a scripted provider, no network."""
from django.test import override_settings
from rest_framework.test import APIClient
from agent.models import ToolCall
from agent.runtime import loop
from agent.tests.skills_support import SkillsCase, isolate_compaction
from agent.tests.support import (install_fake_provider, make_conversation, add_message, make_run)


@override_settings(AGENT={'RUN_INLINE': True})
class SkillRuntimeTests(SkillsCase):
    def setUp(self):
        super().setUp()
        isolate_compaction(self)
        self.fake = install_fake_provider(self)
        self.conversation = make_conversation(self.user)

    def start(self, conversation=None):
        conversation = conversation or self.conversation
        add_message(conversation, 'user', 'Use the fixture skill.')
        run = make_run(conversation)
        status = loop.advance(run.pk)
        run.refresh_from_db()
        self.assertEqual((status, run.error), ('completed', ''))
        return run

    def test_index_then_load_then_reference_are_disclosed_only_on_demand(self):
        self.stored()
        self.stored(name='disabled', description='DISABLED-DESCRIPTION', body='DISABLED-BODY', enabled=False)
        self.fake.call('skill_load', {'name': 'fixture-skill'})
        self.fake.call('skill_read_file', {'name': 'fixture-skill', 'path': 'reference.md'})
        self.fake.reply('Finished')
        run = self.start()
        first, loaded, referenced = self.fake.requests
        prompt = '\n'.join(p.text for p in first.system)
        self.assertIn('fixture-skill: Fixture instructions', prompt)
        self.assertNotIn('BODY-ORCHID-731', str(first))
        self.assertNotIn('REFERENCE-AMBER-992', str(first))
        self.assertIn('BODY-ORCHID-731', str(loaded.messages))
        self.assertNotIn('REFERENCE-AMBER-992', str(loaded.messages))
        self.assertIn('REFERENCE-AMBER-992', str(referenced.messages))
        for request in self.fake.requests:
            self.assertNotIn('DISABLED-BODY', str(request))
            self.assertNotIn('DISABLED-DESCRIPTION', str(request.system))
            self.assertNotIn('BODY-ORCHID-731', str(request.system))
        self.assertEqual(list(ToolCall.objects.filter(run=run).values_list('status', flat=True)),
                         ['succeeded', 'succeeded'])
        self.fake.assert_exhausted()

    def test_disabled_forced_load_cannot_expose_body(self):
        self.stored(enabled=False)
        self.fake.call('skill_load', {'name': 'fixture-skill'}).reply('Unavailable')
        run = self.start()
        self.assertNotEqual(ToolCall.objects.get(run=run).status, 'succeeded')
        self.assertNotIn('BODY-ORCHID-731', str(self.fake.last_request))
        self.fake.assert_exhausted()

    def test_api_edits_refresh_same_and_new_conversation_prompts_and_loaded_body(self):
        row = self.stored()
        self.fake.reply('First')
        self.start()
        client = APIClient()
        client.force_authenticate(self.staff)
        response = client.patch(f'/api/agent/skills/{row.pk}/',
             {'description': 'UPDATED-DESCRIPTION', 'body': 'UPDATED-BODY'}, format='json')
        self.assertEqual(response.status_code, 200)
        for conversation in (self.conversation, make_conversation(self.user)):
            self.fake.call('skill_load', {'name': row.name}).reply('Updated')
            run = self.start(conversation)
            prompt = '\n'.join(p.text for p in self.fake.requests[-2].system)
            self.assertIn('fixture-skill: UPDATED-DESCRIPTION', prompt)
            self.assertNotIn('Fixture instructions', prompt)
            self.assertIn('UPDATED-BODY', str(ToolCall.objects.get(run=run).result))
        self.fake.assert_exhausted()

    @override_settings(AGENT={'RUN_INLINE': True, 'LIMITS': {'max_tool_result_chars': 300}})
    def test_large_reference_respects_dispatcher_result_budget(self):
        row = self.stored()
        row.files.update(content='x' * 2000 + 'TAIL-MUST-BE-TRUNCATED')
        self.fake.call('skill_read_file', {'name': row.name, 'path': 'reference.md'}).reply('Done')
        self.start()
        self.assertNotIn('TAIL-MUST-BE-TRUNCATED', str(self.fake.last_request.messages))
        self.fake.assert_exhausted()
