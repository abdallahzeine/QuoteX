"""A second claimant winning between read and write cannot execute the run twice."""

from django.db import connection
from django.test import TestCase

from agent.tests.support import LoopTestCase, run_statuses


class AtomicClaimRegressionTests(LoopTestCase, TestCase):
    def test_competing_claim_before_update_prevents_duplicate_execution(self):
        self.fake.reply('Winner.').reply('Duplicate execution.')
        interleaved = False

        def competing_claim(execute, sql, params, many, context):
            nonlocal interleaved
            if (not interleaved and sql.startswith('UPDATE "agent_run"')
                    and params and params[0] == 'running'):
                interleaved = True
                # Deterministically let another advance win just before this claimant's
                # write reaches the database. A prior SELECT cannot protect that write.
                self.assertEqual(self.advance(), 'completed')
            return execute(sql, params, many, context)

        with connection.execute_wrapper(competing_claim):
            self.assertEqual(self.advance(), 'completed')
        self.assertTrue(interleaved)
        self.assertEqual(len(self.fake.requests), 1)
        self.assertEqual(self.conversation.messages.filter(role='assistant').count(), 1)
        self.assertEqual(run_statuses(self.run_row), ['running', 'completed'])
