"""Stop arriving during approval recording cannot leave an unwatched paused run."""

from unittest.mock import patch

from django.test import TestCase

from agent.runtime import runs
from agent.runtime.events import EventWriter
from agent.tests.support import LoopTestCase, run_statuses


class ApprovalCancelTests(LoopTestCase, TestCase):
    mode = 'ask'

    def test_cancel_after_approval_event_finishes_instead_of_pausing(self):
        original = EventWriter.emit

        def emit(writer, kind, **payload):
            event = original(writer, kind, **payload)
            if kind == 'tool.approval_required':
                cancelled = runs.cancel(self.reload())
                self.assertEqual(cancelled.status, 'running')
            return event

        self.fake.call('tax_create', {'name': 'VAT', 'rate': '0.15'})
        with patch.object(EventWriter, 'emit', emit):
            self.assertEqual(self.advance(), 'cancelled')
        run = self.assert_finished('cancelled')
        self.assertTrue(run.cancel_requested)
        self.assertIsNotNone(run.finished_at)
        self.assertIsNone(run.active_since)
        self.assertEqual(run_statuses(run), ['running', 'cancelled'])
