"""First API request must recover old jobs before accepting new run control."""
import threading
from unittest.mock import patch
from django.test import TestCase
from agent.tests import test_api
from agent.models import Run
from agent.runtime import executor


class ApiRecoveryTests(TestCase):
    setUp = test_api.AgentHttpTests.setUp
    req = test_api.AgentHttpTests.req

    def test_first_request_recovers_and_resume_queues_once(self):
        with patch.object(executor, '_recovered', False), patch.object(executor, 'submit') as submit:
            run = Run.objects.create(conversation=self.conversation, status='running')
            with self.captureOnCommitCallbacks(execute=True):
                response = self.req('post',f'runs/{run.pk}/resume/',{})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['status'],'queued')
            self.assertEqual(list(run.events.values_list('payload__status',flat=True)),['interrupted','queued'])
            self.assertEqual(self.req('get',f'runs/{run.pk}/').json()['status'],'queued')
            submit.assert_called_once_with(run.pk)

    def test_new_submissions_survive_later_requests(self):
        with patch.object(executor, '_recovered', False), patch.object(executor, 'submit'):
            response = self.req('post',f'conversations/{self.conversation.pk}/messages/',{'text':'hello'})
            self.assertEqual(response.status_code,202)
            run_id = response.json()['id']
            self.assertEqual(self.req('get',f'runs/{run_id}/').json()['status'],'queued')
            self.assertEqual(self.req('post',f'conversations/{self.conversation.pk}/messages/',{'text':'again'}).status_code,409)

    def test_concurrent_startup_waits_for_recovery(self):
        entered, release, done = threading.Event(), threading.Event(), threading.Event()
        def recover():
            entered.set()
            self.assertTrue(release.wait(5))
        with patch.object(executor, '_recovered', False), patch.object(executor, 'recover_interrupted_runs', side_effect=recover) as recovery:
            first = threading.Thread(target=executor.ensure_recovered)
            second = threading.Thread(target=lambda: (executor.ensure_recovered(), done.set()))
            first.start()
            try:
                self.assertTrue(entered.wait(5))
                second.start()
                self.assertFalse(done.wait(.05))
            finally:
                release.set()
                first.join(5)
                if second.ident is not None:
                    second.join(5)
            self.assertTrue(done.is_set())
            recovery.assert_called_once()
