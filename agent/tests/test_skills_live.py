"""Opt-in one-task live acceptance; phase 6 author verifies skip only."""
from django.test import override_settings
from agent.models import Conversation, ToolCall, ToolPolicy
from agent.runtime import runs
from agent.tests.live import live_test, live_connection, live_values
from agent.tests.skills_support import SkillsCase, isolate_compaction
from agent.tools.registry import static_tools


@live_test
@override_settings(AGENT={'RUN_INLINE': True, 'LIMITS': {'max_steps': 6}})
class LiveSkillAcceptanceTests(SkillsCase):
    block_real_network = False

    def test_answer_grounded_in_loaded_instructions_and_reference(self):
        isolate_compaction(self)
        row = self.stored(description='How to compute the fixture dispatch label.',
            body='For the dispatch label, read reference.md with skill_read_file. '
                 'Combine its token with the suffix -VIOLET. Return that label.')
        row.files.update(content='The dispatch token is ORCHID-731.')
        for tool in static_tools():
            if tool.name not in ('skill_load', 'skill_read_file'):
                ToolPolicy.objects.create(tool_name=tool.name, rule='deny')
        conversation = Conversation.objects.create(owner=self.user, connection=live_connection(),
                            model=live_values()['MODEL_ID'], use_memory=False)
        with self.captureOnCommitCallbacks(execute=True):
            run = runs.send_message(conversation, 'Use fixture-skill to give the dispatch label.')
        run.refresh_from_db()
        self.assertEqual((run.status, run.error), ('completed', ''))
        calls = ToolCall.objects.filter(run=run, status='succeeded')
        self.assertTrue(calls.filter(name='skill_load', arguments={'name': row.name}).exists())
        self.assertTrue(calls.filter(name='skill_read_file').exists())
        final = conversation.messages.filter(role='assistant').order_by('-seq').first()
        answer = ' '.join(block.get('text', '') for block in final.content)
        self.assertIn('ORCHID-731-VIOLET', answer)
