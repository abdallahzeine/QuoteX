"""Run events: the writer, delta coalescing, the cursor and pruning (SPEC 7.7, 5)."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from agent.models import RunEvent
from agent.models.choices import EventType, RunStatus
from agent.runtime.events import EVENT_VERSION, EventWriter, events_after, prune_events
from agent.tests.support import make_run


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def rows(run):
    return [(event.seq, event.type, event.payload) for event in run.events.order_by("seq")]


class EmitTests(TestCase):
    def test_appends_with_increasing_seq_and_the_version(self):
        run = make_run()
        writer = EventWriter(run.id)
        first = writer.emit(EventType.MESSAGE_START, seq=2, role="assistant")
        second = writer.emit("message.end", seq=2, usage={"input_tokens": 1})
        self.assertIsInstance(first, RunEvent)
        self.assertEqual(EVENT_VERSION, 1)
        self.assertEqual(rows(run), [
            (1, "message.start", {"seq": 2, "role": "assistant", "v": 1}),
            (2, "message.end", {"seq": 2, "usage": {"input_tokens": 1}, "v": 1}),
        ])
        self.assertEqual(second.seq, 2)

    def test_a_new_writer_continues_after_the_highest_seq(self):
        run = make_run()
        RunEvent.objects.create(run=run, seq=7, type="run.status", payload={"v": 1})
        other = make_run()
        RunEvent.objects.create(run=other, seq=40, type="run.status", payload={"v": 1})
        self.assertEqual(EventWriter(run.id).status("running").seq, 8)
        self.assertEqual(EventWriter(run.id).status("completed").seq, 9)

    def test_status_shorthand(self):
        run = make_run()
        event = EventWriter(run.id).status(RunStatus.AWAITING_APPROVAL)
        self.assertEqual((event.type, event.payload),
                         ("run.status", {"status": "awaiting_approval", "v": 1}))


class TextCoalescingTests(TestCase):
    def writer(self, run, clock, **limits):
        writer = EventWriter(run.id, clock=clock, **limits)
        writer.text("start")
        writer.flush()  # a text.delta was just written at clock 0
        return writer

    def deltas(self, run):
        return [event.payload["text"] for event in run.events.order_by("seq")
                if event.type == "text.delta"]

    def test_deltas_wait_for_the_time_window(self):
        run, clock = make_run(), FakeClock()
        writer = self.writer(run, clock, flush_ms=100, flush_chars=1_000)
        clock.now = 0.03
        writer.text("ab")
        clock.now = 0.06
        writer.text("cd")
        self.assertEqual(self.deltas(run), ["start"])
        clock.now = 0.15
        writer.text("ef")
        self.assertEqual(self.deltas(run), ["start", "abcdef"])
        clock.now = 0.18
        writer.text("gh")
        self.assertEqual(self.deltas(run), ["start", "abcdef"])
        writer.flush()
        self.assertEqual(self.deltas(run), ["start", "abcdef", "gh"])

    def test_deltas_are_written_once_enough_characters_are_buffered(self):
        run, clock = make_run(), FakeClock()
        writer = self.writer(run, clock, flush_ms=10_000, flush_chars=10)
        writer.text("01234")
        self.assertEqual(self.deltas(run), ["start"])
        writer.text("56789")
        self.assertEqual(self.deltas(run), ["start", "0123456789"])

    @override_settings(AGENT={"DELTA_FLUSH_CHARS": 5, "DELTA_FLUSH_MS": 60_000})
    def test_limits_default_to_the_module_settings(self):
        run, clock = make_run(), FakeClock()
        writer = self.writer(run, clock)
        writer.text("abcd")
        clock.now = 30.0  # well inside the 60 s window
        self.assertEqual(self.deltas(run), ["start"])
        writer.text("e")
        self.assertEqual(self.deltas(run), ["start", "abcde"])

    def test_emit_flushes_buffered_text_first(self):
        run, clock = make_run(), FakeClock()
        writer = self.writer(run, clock, flush_ms=10_000, flush_chars=1_000)
        writer.text("Hel")
        writer.text("lo")
        writer.emit(EventType.MESSAGE_END, seq=2, usage={})
        self.assertEqual([(t, p.get("text")) for _, t, p in rows(run)],
                         [("text.delta", "start"), ("text.delta", "Hello"),
                          ("message.end", None)])
        self.assertEqual(rows(run)[1][2], {"text": "Hello", "v": 1})

    def test_flush_with_nothing_buffered_writes_nothing(self):
        run = make_run()
        writer = EventWriter(run.id, clock=FakeClock())
        writer.flush()
        writer.flush()
        self.assertEqual(run.events.count(), 0)


class EventsAfterTests(TestCase):
    def test_cursor_order_and_limit(self):
        run, other = make_run(), make_run()
        writer = EventWriter(run.id)
        for index in range(5):
            writer.status(f"s{index}")
        EventWriter(other.id).status("running")
        self.assertEqual([e.seq for e in events_after(run.id)], [1, 2, 3, 4, 5])
        self.assertEqual([e.seq for e in events_after(run.id, after=3)], [4, 5])
        self.assertEqual([e.seq for e in events_after(run.id, after=1, limit=2)], [2, 3])
        self.assertEqual(events_after(run.id, after=5), [])


class PruneTests(TestCase):
    def age(self, run, days, now):
        run.events.update(created_at=now - timedelta(days=days))

    def test_deletes_old_events_of_final_runs_only(self):
        now = timezone.now()
        old_done = make_run(status=RunStatus.COMPLETED)
        old_failed = make_run(status=RunStatus.FAILED)
        old_paused = make_run(status=RunStatus.AWAITING_APPROVAL)
        old_interrupted = make_run(status=RunStatus.INTERRUPTED)
        recent_done = make_run(status=RunStatus.CANCELLED)
        for run in (old_done, old_failed, old_paused, old_interrupted, recent_done):
            writer = EventWriter(run.id)
            writer.status("a")
            writer.status("b")
        for run in (old_done, old_failed, old_paused, old_interrupted):
            self.age(run, 8, now)
        self.age(recent_done, 6, now)
        self.assertEqual(prune_events(now=now), 4)
        self.assertEqual(old_done.events.count(), 0)
        self.assertEqual(old_failed.events.count(), 0)
        self.assertEqual(old_paused.events.count(), 2)
        self.assertEqual(old_interrupted.events.count(), 2)
        self.assertEqual(recent_done.events.count(), 2)

    def test_retention_can_be_given_or_configured(self):
        now = timezone.now()
        run = make_run(status=RunStatus.COMPLETED)
        EventWriter(run.id).status("completed")
        self.age(run, 3, now)
        self.assertEqual(prune_events(now=now), 0)
        self.assertEqual(prune_events(older_than_days=2, now=now), 1)
        other = make_run(status=RunStatus.COMPLETED)
        EventWriter(other.id).status("completed")
        self.age(other, 3, now)
        with override_settings(AGENT={"EVENT_RETENTION_DAYS": 1}):
            self.assertEqual(prune_events(now=now), 1)
