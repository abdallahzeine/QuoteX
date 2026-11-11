"""Stop prevents model requests before attempts and interrupts retry waits."""

from django.test import override_settings

from agent.models import Run
from agent.runtime.model_step import RunCancelled
from agent.tests.test_model_step import StepCase


@override_settings(AGENT={'RETRY_BACKOFF_S': (2, 6)})
class BackoffCancelTests(StepCase):
    def cancel(self, *_):
        Run.objects.filter(pk=self.run_row.pk).update(cancel_requested=True)

    def test_cancel_before_first_attempt_never_opens_a_stream(self):
        self.cancel()
        self.fake.reply('Too late.')
        with self.assertRaises(RunCancelled):
            self.step()
        self.assertEqual(self.fake.requests, [])

    def test_cancel_during_backoff_never_starts_the_next_attempt(self):
        self.fake.fail('rate_limit').reply('Too late.')
        self.sleep.side_effect = self.cancel
        with self.assertRaises(RunCancelled):
            self.step()
        self.assertEqual(len(self.fake.requests), 1)
        self.assertLessEqual(sum(call.args[0] for call in self.sleep.call_args_list), .1)

    def test_cancel_at_end_of_backoff_is_checked_before_retry(self):
        elapsed = 0

        def wait(seconds):
            nonlocal elapsed
            elapsed += seconds
            if elapsed >= 2 - 1e-9:
                self.cancel()

        self.fake.fail('rate_limit').reply('Too late.')
        self.sleep.side_effect = wait
        with self.assertRaises(RunCancelled):
            self.step()
        self.assertEqual(len(self.fake.requests), 1)
