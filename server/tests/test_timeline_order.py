import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.server import Database, build_task_timeline_page, utc_now_iso


class TimelineOrderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Database(Path(self.temp.name) / "tasks.db")
        self.db.init_db()
        self.task_id = "timeline-test"
        self.db.create_task({
            "task_id": self.task_id, "device_id": "synthetic-device", "user_id": "synthetic-user",
            "prompt": "test", "status": "Success", "message": "ready",
            "created_at": utc_now_iso(), "updated_at": utc_now_iso(),
        })

    def event(self, body, event_type="user_message"):
        return self.db.log_event(self.task_id, actor="user" if event_type == "user_message" else "assistant",
                                 event_type=event_type, message_text=body)

    def test_same_second_keeps_insertion_order_in_full_and_incremental_responses(self):
        with patch("server.server.utc_now_iso", return_value="2026-10-13T06:38:05+00:00"):
            first = self.event("request")
            second = self.event("response", "assistant_message")
            third = self.event("next request")
        events, cursor = build_task_timeline_page(self.db, self.task_id)
        self.assertEqual([first, second, third], [row["event_id"] for row in events])
        self.assertEqual(sorted(row["event_sequence"] for row in events), [row["event_sequence"] for row in events])
        delta, delta_cursor = build_task_timeline_page(self.db, self.task_id, after_event_id=first)
        self.assertEqual(events[1:], delta)
        self.assertEqual(third, cursor)
        self.assertEqual(third, delta_cursor)

    def test_delta_pagination_does_not_skip_oldest_unread_messages(self):
        first = self.event("anchor")
        expected = [self.event(f"message {index}") for index in range(10)]
        actual = []
        cursor = first
        while True:
            events, next_cursor = build_task_timeline_page(self.db, self.task_id, limit=2, after_event_id=cursor)
            if next_cursor == cursor:
                break
            actual.extend(row["event_id"] for row in events)
            cursor = next_cursor
        self.assertEqual(expected, actual)

    def test_event_committed_during_response_is_not_acknowledged_before_delivery(self):
        first = self.event("first")
        original = self.db.list_events
        late_ids = []

        def read_then_append(*args, **kwargs):
            rows = original(*args, **kwargs)
            late_ids.append(self.event("committed after the read"))
            return rows

        with patch.object(self.db, "list_events", side_effect=read_then_append):
            events, cursor = build_task_timeline_page(self.db, self.task_id)
        self.assertEqual([first], [row["event_id"] for row in events])
        self.assertEqual(first, cursor)
        delta, next_cursor = build_task_timeline_page(self.db, self.task_id, after_event_id=cursor)
        self.assertEqual(late_ids, [row["event_id"] for row in delta])
        self.assertEqual(late_ids[-1], next_cursor)

    def test_hidden_events_advance_cursor_without_skipping_next_chat_message(self):
        anchor = self.event("request")
        hidden = self.event("raw analysis", "agent_raw_output")
        events, cursor = build_task_timeline_page(self.db, self.task_id, after_event_id=anchor)
        self.assertEqual([], events)
        self.assertEqual(hidden, cursor)
        visible = self.event("response", "assistant_message")
        delta, _ = build_task_timeline_page(self.db, self.task_id, after_event_id=cursor)
        self.assertEqual([visible], [row["event_id"] for row in delta])

    def test_final_edited_prompt_is_available_after_transient_conversation_state_is_replaced(self):
        self.db.log_event(self.task_id, actor="user", event_type="user_message",
                          message_text="전송했어요", payload={
                              "request_action": "submit_initial_prompt",
                              "final_generation_prompt": "사용자가 편집한 최종 명세",
                          })
        events, _ = build_task_timeline_page(self.db, self.task_id)
        self.assertEqual("사용자가 편집한 최종 명세", events[0]["submitted_prompt"])
        self.assertEqual("전송했어요", events[0]["body"])


if __name__ == "__main__":
    unittest.main()
