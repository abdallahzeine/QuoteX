"""Real context/catalogue/dispatch, with only skills/compaction and web I/O isolated."""
from unittest.mock import patch
from django.test import override_settings
from agent.models import AgentSettings, MemoryItem, Run, ToolCall, ToolPolicy
from agent.runtime import loop, runs
from agent.runtime.dispatcher import ApprovalDecision
from agent.tests.memory_support import MemoryCase, isolate_unrelated, note
from agent.tests.support import add_message, install_fake_provider, make_conversation, make_run
from agent.tests.web_support import block_network
from agent.tools.web.fetch import FetchedPage


@override_settings(AGENT={'RUN_INLINE': True})
class MemoryRuntimeTests(MemoryCase):
    def setUp(self):
        super().setUp()
        isolate_unrelated(self)
        block_network(self)
        self.fake = install_fake_provider(self)

    def start(self, conversation=None):
        conversation = conversation or self.conversation
        add_message(conversation, 'user', 'Use the fixture memory.')
        run = make_run(conversation)
        status = loop.advance(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.error, '')
        return run, status

    def test_owner_only_pins_and_index_refresh_in_subsequent_conversation(self):
        own = note(self.user, title='Own fixture', content='violet-crate-731', pinned=True)
        note(self.user, title='Own index', content='index body must not leak')
        note(None, scope='workspace', title='Shared fixture', content='shared-amber', pinned=True)
        note(self.other, title='Private fixture', content='private-cobalt', pinned=True)
        note(self.user, title='Disabled fixture', content='disabled-pink', enabled=False, pinned=True)
        for owner, present, absent in ((self.user, 'violet-crate-731', 'private-cobalt'),
                                       (self.other, 'private-cobalt', 'violet-crate-731')):
            self.fake.reply('Acknowledged')
            _, status = self.start(make_conversation(owner))
            self.assertEqual(status, 'completed')
            text = '\n'.join(p.text for p in self.fake.last_request.system)
            self.assertIn(present, text)
            self.assertIn('shared-amber', text)
            self.assertNotIn(absent, text)
            self.assertNotIn('disabled-pink', text)
            self.assertNotIn('index body must not leak', text)
            if owner == self.user:
                self.assertIn('Own index', text)
        own.content = 'updated-violet-992'
        own.save()
        self.fake.reply('Updated')
        self.start(make_conversation(self.user))
        text = '\n'.join(p.text for p in self.fake.last_request.system)
        self.assertIn(own.content, text)
        self.assertNotIn('violet-crate-731', text)

    def test_use_memory_false_has_no_memory_prompt_or_tools_even_forced_write(self):
        note(self.user, content='private-violet-731', pinned=True)
        conversation = make_conversation(self.user, use_memory=False)
        self.fake.call('memory_save', {'title': 'Forbidden', 'content': 'fixture', 'kind': 'fact'}).reply('Done')
        run, status = self.start(conversation)
        self.assertEqual(status, 'completed')
        request = self.fake.requests[0]
        self.assertNotIn('private-violet-731', '\n'.join(p.text for p in request.system))
        self.assertFalse(any(t.name.startswith('memory_') for t in request.tools))
        self.assertNotEqual(ToolCall.objects.get(run=run).status, 'succeeded')
        self.assertEqual(MemoryItem.objects.count(), 1)

    def exercise_write(self, operation, mode, *, taint=False, approve=True):
        row = note(self.user, title='Original', content='Original body')
        args = {'save': {'title': 'Saved fixture', 'content': 'violet', 'kind': 'fact'},
                'update': {'memory_id': row.pk, 'content': 'Changed body'},
                'delete': {'memory_id': row.pk}}[operation]
        name = 'memory_'+operation
        settings = AgentSettings.load()
        settings.memory_write_mode = mode
        settings.save()
        conversation = make_conversation(self.user, permission_mode='full_auto' if mode != 'auto' or taint else 'ask',
                                         grants=[name] if taint else [])
        if taint:
            ToolPolicy.objects.update_or_create(tool_name=name, defaults={'rule': 'allow'})
            # Both calls are in ONE model message. Real web handler, only fetch I/O fake.
            self.fake.calls(('web_fetch', {'url': 'https://example.org/fixture'}), (name, args))
        else:
            self.fake.call(name, args)
        self.fake.reply('Finished')
        before = list(MemoryItem.objects.order_by('pk').values())
        page = FetchedPage('https://example.org/fixture', 'https://example.org/fixture', 200,
                           'text/plain', 'External fixture data', False)
        with patch('agent.tools.web.fetch.fetch_page', return_value=page):
            run, status = self.start(conversation)
            call = ToolCall.objects.get(run=run, name=name)
            if mode == 'ask' or taint:
                self.assertEqual(status, 'awaiting_approval')
                self.assertEqual(call.status, 'pending_approval')
                self.assertEqual(list(MemoryItem.objects.order_by('pk').values()), before)
                if taint:
                    self.assertTrue(run.tainted)
                    self.assertEqual(call.decided_by, 'taint')
                with self.captureOnCommitCallbacks(execute=True):
                    runs.approve(run, [ApprovalDecision(call.pk, approve, reason='fixture decision')])
                run.refresh_from_db()
                self.assertEqual((run.status, run.error), ('completed', ''))
            else:
                self.assertEqual(status, 'completed')
            call.refresh_from_db()
        if mode == 'off' or not approve:
            self.assertEqual(list(MemoryItem.objects.order_by('pk').values()), before)
            self.assertNotEqual(call.status, 'succeeded')
        else:
            self.assertEqual(call.status, 'succeeded', call.result)
            if operation == 'save':
                self.assertTrue(MemoryItem.objects.filter(title='Saved fixture', source='agent',
                                source_conversation=conversation, owner=self.user).exists())
            elif operation == 'update':
                row.refresh_from_db()
                self.assertEqual(row.content, 'Changed body')
            else:
                self.assertFalse(MemoryItem.objects.filter(pk=row.pk).exists())
        self.fake.assert_exhausted()


# Separate test cases preserve DB/provider isolation for every approval boundary.
def write_case(operation, mode, taint=False, approve=True):
    def test(self):
        self.exercise_write(operation, mode, taint=taint, approve=approve)
    return test


for operation in ('save', 'update', 'delete'):
    for mode in ('off', 'ask', 'auto'):
        setattr(MemoryRuntimeTests, f'test_{operation}_mode_{mode}', write_case(operation, mode))
    setattr(MemoryRuntimeTests, f'test_{operation}_ask_denied', write_case(operation, 'ask', approve=False))
    for approval in (True, False):
        setattr(MemoryRuntimeTests, f'test_{operation}_same_message_taint_approval_{approval}',
                write_case(operation, 'auto', taint=True, approve=approval))
