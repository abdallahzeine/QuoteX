"""Independent request/worker writers share one transactional event sequence."""

from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase

from agent.models import Run
from agent.runtime import executor, loop, runs
from agent.runtime.events import EventWriter
from agent.tests.support import make_run, run_statuses


class EventRaceTests(TestCase):
    def test_interleaved_writers_allocate_fresh_sequences(self):
        run = make_run()
        worker, request = EventWriter(run.id), EventWriter(run.id)
        worker.status('running')
        request.status('cancelled')
        worker.emit('message.end', seq=1, usage={})
        self.assertEqual(list(run.events.values_list('seq', flat=True)), [1, 2, 3])

    def test_finish_rolls_back_status_when_its_event_cannot_be_written(self):
        run = make_run(status='running')
        writer = EventWriter(run.id)
        with patch.object(writer, 'status', side_effect=OperationalError('disk failure')):
            with self.assertRaises(OperationalError):
                loop.finish(run, 'completed', events=writer)
        run.refresh_from_db()
        self.assertEqual(run.status, 'running')
        self.assertIsNone(run.finished_at)

    def test_stale_worker_cannot_overwrite_cancelled_run(self):
        run = make_run(status='awaiting_approval')
        stale = Run.objects.get(pk=run.pk)
        writer = EventWriter(run.id)
        runs.cancel(run)
        loop.finish(stale, 'failed', events=writer, error='late worker failure')
        stale.refresh_from_db()
        self.assertEqual(stale.status, 'cancelled')
        self.assertEqual(run_statuses(run), ['cancelled'])

    def test_recovery_status_and_event_roll_back_together(self):
        run = make_run(status='running')
        with patch.object(EventWriter, 'status', side_effect=OperationalError('disk failure')):
            with self.assertRaises(OperationalError):
                executor.recover_interrupted_runs()
        run.refresh_from_db()
        self.assertEqual(run.status, 'running')
