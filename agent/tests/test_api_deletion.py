"""Conversation deletion must retain audit while work can still execute."""
from unittest.mock import patch
from django.test import TestCase
from django.db import transaction
from agent.tests import test_api
from agent.models import Conversation, Run, ToolCall
from agent.runtime import runs


class ConversationDeletionTests(TestCase):
    setUp = test_api.AgentHttpTests.setUp
    req = test_api.AgentHttpTests.req

    def test_active_states_preserve_conversation_and_audit_even_after_cancel_request(self):
        for status in ('queued','running','awaiting_approval'):
            with self.subTest(status=status):
                run = Run.objects.create(conversation=self.conversation,status=status,cancel_requested=True)
                call = ToolCall.objects.create(run=run,message_seq=1,tool_use_id='t',name='tax_create',source='erp',risk='write')
                self.assertEqual(self.req('delete',f'conversations/{self.conversation.pk}/').status_code,409)
                self.assertTrue(ToolCall.objects.filter(pk=call.pk).exists())
                run.status='completed'; run.save()

    def test_terminal_states_can_be_deleted(self):
        for status in ('completed','failed','interrupted','cancelled'):
            row = Conversation.objects.create(owner=self.user)
            Run.objects.create(conversation=row,status=status)
            self.assertEqual(self.req('delete',f'conversations/{row.pk}/').status_code,204)
            self.assertFalse(Conversation.objects.filter(pk=row.pk).exists())

    def test_submission_winning_lock_is_seen_by_deletion(self):
        # Controlled interleaving at lock acquisition, using the real send transaction.
        manager = Conversation.objects
        observed = []
        original = manager.select_for_update
        def send_then_lock(*args, **kwargs):
            with patch.object(manager,'select_for_update',side_effect=original):
                observed.append(runs.send_message(self.conversation,'create tax').status)
            self.assertTrue(transaction.get_connection().in_atomic_block)
            return original(*args, **kwargs)
        with patch.object(manager,'select_for_update',side_effect=send_then_lock), patch('agent.runtime.executor.submit'):
            response = self.req('delete',f'conversations/{self.conversation.pk}/')
        self.assertEqual(response.status_code,409)
        self.assertEqual(observed,['queued'])
        # The injected send shares this test connection/transaction, so rejection
        # rolls it back; separate production transactions retain the submitted run.
