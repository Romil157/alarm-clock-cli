"""Automated unit tests for alarm_clock.py."""

from datetime import datetime, timedelta
import unittest

from alarm_clock import (
    AlarmCLI,
    AlarmManager,
    AlarmScheduler,
    AlarmStatus,
    parse_alarm_time,
)


class TestParseAlarmTime(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 2, 10, 30, 15)

    def test_future_time_today(self) -> None:
        result = parse_alarm_time("14:45", now=self.now)
        self.assertEqual(result, datetime(2026, 12, 2, 14, 45))

    def test_past_time_schedules_tomorrow(self) -> None:
        result = parse_alarm_time("07:30", now=self.now)
        self.assertEqual(result, datetime(2026, 12, 3, 7, 30))

    def test_current_minute_schedules_tomorrow(self) -> None:
        result = parse_alarm_time("10:30", now=self.now)
        self.assertEqual(result, datetime(2026, 12, 3, 10, 30))

    def test_invalid_formats_raise_value_error(self) -> None:
        for bad in ("25:00", "12:60", "7:30am", "abc", "1230", "-1:00"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_alarm_time(bad, now=self.now)


class TestAlarmManager(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 2, 10, 0, 0)
        self.manager = AlarmManager()

    def test_add_multiple_and_duplicate_times(self) -> None:
        a1 = self.manager.add_alarm("11:00", "Standup", now=self.now)
        a2 = self.manager.add_alarm("11:00", "Coffee", now=self.now)
        self.assertEqual(a1.id, 1)
        self.assertEqual(a2.id, 2)
        self.assertEqual(len(self.manager.list_alarms()), 2)

    def test_trigger_multiple_simultaneous_alarms(self) -> None:
        self.manager.add_alarm("10:05", "First", now=self.now)
        self.manager.add_alarm("10:05", "Second", now=self.now)
        self.manager.add_alarm("10:10", "Later", now=self.now)

        due = self.manager.check_due_alarms(now=self.now + timedelta(minutes=5))
        self.assertEqual([a.id for a in due], [1, 2])
        self.assertEqual(due[0].status, AlarmStatus.RINGING)
        self.assertEqual(due[1].status, AlarmStatus.RINGING)

    def test_cancel_pending_and_ringing_alarm(self) -> None:
        a1 = self.manager.add_alarm("10:05", "Pending", now=self.now)
        cancelled = self.manager.cancel_alarm(a1.id)
        self.assertEqual(cancelled.status, AlarmStatus.CANCELLED)

        with self.assertRaises(ValueError):
            self.manager.cancel_alarm(a1.id)

    def test_stop_ringing_alarm(self) -> None:
        a1 = self.manager.add_alarm("10:05", "Wake up", now=self.now)
        with self.assertRaises(ValueError):
            self.manager.stop_alarm(a1.id)

        self.manager.check_due_alarms(now=self.now + timedelta(minutes=5))
        stopped = self.manager.stop_alarm(a1.id)
        self.assertEqual(stopped.status, AlarmStatus.COMPLETED)

    def test_snooze_ringing_alarm(self) -> None:
        a1 = self.manager.add_alarm("10:05", "Wake up", now=self.now)
        with self.assertRaises(ValueError):
            self.manager.snooze_alarm(a1.id, minutes=5, now=self.now)

        ring_time = self.now + timedelta(minutes=5)
        self.manager.check_due_alarms(now=ring_time)
        snoozed = self.manager.snooze_alarm(a1.id, minutes=10, now=ring_time)
        self.assertEqual(snoozed.status, AlarmStatus.PENDING)
        self.assertEqual(snoozed.trigger_time, ring_time + timedelta(minutes=10))

    def test_invalid_alarm_id_raises_key_error(self) -> None:
        with self.assertRaises(KeyError):
            self.manager.cancel_alarm(999)


class TestAlarmCLIAndScheduler(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = AlarmManager()
        self.cli = AlarmCLI(self.manager)

    def test_cli_commands_and_error_handling(self) -> None:
        out, cont = self.cli.execute_command("add 23:59 Late")
        self.assertTrue(cont)
        self.assertIn("Alarm #1 set", out)

        out, cont = self.cli.execute_command("list")
        self.assertTrue(cont)
        self.assertIn("Late", out)

        out, cont = self.cli.execute_command("add badtime")
        self.assertTrue(cont)
        self.assertIn("Error:", out)

        out, cont = self.cli.execute_command("unknown")
        self.assertTrue(cont)
        self.assertIn("Unknown command", out)

        out, cont = self.cli.execute_command("quit")
        self.assertFalse(cont)
        self.assertEqual(out, "Goodbye!")

    def test_scheduler_start_and_stop(self) -> None:
        triggered = []
        scheduler = AlarmScheduler(
            self.manager, on_trigger=triggered.append, poll_interval=0.05
        )
        scheduler.start()
        scheduler.stop()
        self.assertEqual(triggered, [])


if __name__ == "__main__":
    unittest.main()
