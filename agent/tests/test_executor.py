"""The executor: inline runs for tests, the pool's one-job-per-run rule and size, and
recovery of runs a stopped process left behind (SPEC 3.1, 3.2, 7.2).

Pool tests replace ``loop.advance`` with a recorder that blocks until released: the
executor knows nothing about models or tools, so only the calls it makes matter. They use
TransactionTestCase because worker threads are involved.
"""

import threading

from django.test import TestCase, TransactionTestCase, override_settings

from agent.models import Run, RunEvent
from agent.models.choices import RunStatus
from agent.runtime import executor
from agent.tests.support import LoopTestCase, make_run, replace_function

WAIT_S = 5


class BlockingAdvance:
    """Records each ``advance(run_id)``; a call for a run blocks until ``release(run_id)``.
    ``overlaps`` lists runs that were advanced by two threads at once."""

    def __init__(self):
        self.condition = threading.Condition()
        self.calls: list[int] = []
        self.active: set[int] = set()
        self.overlaps: list[int] = []
        self.released: set[int] = set()

    def __call__(self, run_id):
        with self.condition:
            self.calls.append(run_id)
            if run_id in self.active:
                self.overlaps.append(run_id)
            self.active.add(run_id)
            self.condition.notify_all()
            self.condition.wait_for(lambda: run_id in self.released, timeout=WAIT_S)
            self.active.discard(run_id)
        return "completed"

    def release(self, *run_ids):
        with self.condition:
            self.released.update(run_ids)
            self.condition.notify_all()

    def wait_for_calls(self, count, timeout=WAIT_S) -> bool:
        with self.condition:
            return self.condition.wait_for(lambda: len(self.calls) >= count, timeout=timeout)


class PoolCase(TransactionTestCase):
    def setUp(self):
        executor.shutdown(wait=True)
        self.addCleanup(executor.shutdown, wait=True)
        self.advance = BlockingAdvance()
        self.addCleanup(self.advance.release, *range(1, 100))
        replace_function(self, "agent.runtime.loop", "advance", self.advance)


class OneJobPerRunTests(PoolCase):
    def test_submits_while_a_job_runs_make_one_more_pass(self):
        executor.submit(1)
        self.assertTrue(self.advance.wait_for_calls(1))
        for _ in range(3):
            executor.submit(1)
        self.advance.release(1)
        executor.shutdown(wait=True)
        self.assertEqual(self.advance.calls, [1, 1])
        self.assertEqual(self.advance.overlaps, [])

    def test_a_submit_while_queued_does_not_add_a_job(self):
        with override_settings(AGENT={"LIMITS": {"max_concurrent_runs": 1}}):
            executor.submit(1)
            self.assertTrue(self.advance.wait_for_calls(1))
            executor.submit(2)  # waits for the only worker
            executor.submit(2)
            executor.submit(2)
            self.advance.release(1, 2)
            executor.shutdown(wait=True)
        self.assertEqual(self.advance.calls.count(1), 1)
        # Never a second job: one pass, plus at most one for the marks (whether a mark
        # made before the job starts counts is left to the implementation).
        self.assertIn(self.advance.calls.count(2), (1, 2))
        self.assertEqual(self.advance.overlaps, [])

    def test_the_pool_starts_again_after_shutdown(self):
        executor.submit(1)
        self.advance.release(1)
        executor.shutdown(wait=True)
        executor.submit(2)
        self.advance.release(2)
        self.assertTrue(self.advance.wait_for_calls(2))
        self.assertEqual(self.advance.calls, [1, 2])


class PoolSizeTests(PoolCase):
    @override_settings(AGENT={"LIMITS": {"max_concurrent_runs": 1}})
    def test_extra_runs_wait_for_a_free_worker(self):
        executor.submit(1)
        executor.submit(2)
        self.assertTrue(self.advance.wait_for_calls(1))
        self.assertFalse(self.advance.wait_for_calls(2, timeout=0.3))
        self.advance.release(1, 2)
        executor.shutdown(wait=True)
        self.assertEqual(self.advance.calls, [1, 2])

    @override_settings(AGENT={"LIMITS": {"max_concurrent_runs": 2}})
    def test_two_runs_advance_at_once(self):
        executor.submit(1)
        executor.submit(2)
        self.assertTrue(self.advance.wait_for_calls(2))  # both entered, neither released
        self.assertEqual(sorted(self.advance.calls), [1, 2])
        self.advance.release(1, 2)


@override_settings(AGENT={"RUN_INLINE": True})
class InlineTests(LoopTestCase, TestCase):
    def test_submit_runs_the_loop_in_the_calling_thread(self):
        self.fake.reply("Done.")
        self.assertIsNone(executor.submit(self.run_row.id))
        self.assert_finished("completed")


class RecoveryTests(TestCase):
    def test_marks_queued_and_running_runs_interrupted(self):
        from django.utils import timezone

        since = timezone.now()
        queued = make_run(status=RunStatus.QUEUED)
        running = make_run(status=RunStatus.RUNNING, active_seconds=10, active_since=since)
        RunEvent.objects.create(run=running, seq=1, type="run.status",
                                payload={"status": "running", "v": 1})
        others = [make_run(status=status) for status in (
            RunStatus.AWAITING_APPROVAL, RunStatus.COMPLETED, RunStatus.FAILED,
            RunStatus.CANCELLED, RunStatus.INTERRUPTED)]
        self.assertEqual(executor.recover_interrupted_runs(), 2)
        for run in (queued, running):
            run.refresh_from_db()
            self.assertEqual(run.status, RunStatus.INTERRUPTED)
            self.assertIsNone(run.active_since)
        self.assertEqual(running.active_seconds, 10)
        self.assertEqual([(e.seq, e.type, e.payload) for e in running.events.all()][-1],
                         (2, "run.status", {"status": "interrupted", "v": 1}))
        self.assertEqual(queued.events.count(), 1)
        for run in others:
            status = run.status
            run.refresh_from_db()
            self.assertEqual(run.status, status)
            self.assertFalse(run.events.exists())
        self.assertEqual(executor.recover_interrupted_runs(), 0)

    def test_ensure_recovered_runs_once_per_process(self):
        executor.ensure_recovered()
        later = make_run(status=RunStatus.RUNNING)
        executor.ensure_recovered()
        self.assertEqual(Run.objects.get(pk=later.pk).status, RunStatus.RUNNING)
