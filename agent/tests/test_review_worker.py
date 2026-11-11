"""Worker setup and teardown failures cannot silently strand active runs."""

from unittest.mock import patch
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import OperationalError, connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase

from agent.runtime import executor
from agent.runtime.events import EventWriter
from agent.tests.support import LoopTestCase, make_run, run_statuses


class WorkerLifecycleTests(LoopTestCase, TestCase):
    def test_writer_initialization_failure_is_finished(self):
        with patch.object(EventWriter, '__init__', side_effect=RuntimeError('broken writer')):
            with self.assertLogs('agent', level='ERROR'):
                self.advance()
        run = self.reload()
        self.assertIn(run.status, ('failed', 'interrupted'))
        self.assertIsNone(run.active_since)

    def test_first_status_lock_is_retried(self):
        original = EventWriter.status
        attempts = []

        def status(writer, value):
            attempts.append(value)
            if len(attempts) == 1:
                raise OperationalError('database is locked')
            return original(writer, value)

        self.fake.reply('Done.')
        with patch.object(EventWriter, 'status', status):
            self.assertEqual(self.advance(), 'completed')
        self.assertEqual(run_statuses(self.run_row), ['running', 'completed'])

    def test_final_status_lock_retries_without_replaying_the_model(self):
        original = EventWriter.status
        failed = False

        def status(writer, value):
            nonlocal failed
            if value == 'completed' and not failed:
                failed = True
                raise OperationalError('database is locked')
            return original(writer, value)

        self.fake.reply('Done.')
        with patch.object(EventWriter, 'status', status):
            self.assertEqual(self.advance(), 'completed')
        self.assertEqual(len(self.fake.requests), 1)
        self.assertEqual(run_statuses(self.run_row), ['running', 'completed'])

    def test_persistently_broken_events_leave_an_inactive_recoverable_run(self):
        with patch.object(EventWriter, 'status', side_effect=OperationalError('database is locked')) as status:
            with self.assertLogs('agent', level='ERROR'):
                self.advance()
        run = self.reload()
        self.assertIn(run.status, ('failed', 'interrupted'))
        self.assertIsNone(run.active_since)
        self.assertLessEqual(status.call_count, 8)


@patch('agent.runtime.executor.effective_limits', return_value=SimpleNamespace(max_concurrent_runs=1))
class WorkerExceptionLoggingTests(SimpleTestCase):
    def test_background_future_exception_is_observed_and_logged(self, limits):
        executor.shutdown(wait=True)
        with patch('agent.runtime.executor.loop.advance', side_effect=RuntimeError('worker crashed')):
            with self.assertLogs('agent', level='ERROR') as logs:
                executor.submit(7654321)
                executor.shutdown(wait=True)
        self.assertIn('7654321', '\n'.join(logs.output))
        self.assertIn('worker crashed', '\n'.join(logs.output))


class ConcurrentEventTests(TransactionTestCase):
    def test_worker_and_request_connections_append_without_collisions(self):
        run = make_run(status='running')
        ready = Barrier(2)

        def write():
            try:
                writer = EventWriter(run.id)
                ready.wait(timeout=5)
                for index in range(10):
                    writer.emit('message.end', seq=index, usage={})
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(write) for _ in range(2)]
            for future in futures:
                future.result(timeout=10)
        self.assertEqual(list(run.events.values_list('seq', flat=True)), list(range(1, 21)))
