"""Command-line alarm clock application using only the Python standard library."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import sys
import threading
from typing import Callable, Optional


class AlarmStatus(Enum):
    """Lifecycle states for an alarm."""

    PENDING = "PENDING"
    RINGING = "RINGING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


@dataclass
class Alarm:
    """Represents a single scheduled alarm."""

    id: int
    trigger_time: datetime
    label: str
    status: AlarmStatus = AlarmStatus.PENDING


def parse_alarm_time(time_str: str, now: Optional[datetime] = None) -> datetime:
    """Parse an HH:MM (24-hour) string into the next upcoming datetime.

    If the specified time has already passed (or equals ``now``'s minute),
    it is scheduled for the following day.
    """
    parts = time_str.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError("Invalid time format. Use HH:MM (24-hour, e.g. 07:30).")

    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("Hour must be 00-23 and minute must be 00-59.")

    current = now or datetime.now()
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return target


class AlarmManager:
    """Thread-safe manager for creating, querying, and updating alarms."""

    def __init__(self) -> None:
        self._alarms: dict[int, Alarm] = {}
        self._next_id: int = 1
        self._lock = threading.Lock()

    def add_alarm(
        self, time_str: str, label: str = "", now: Optional[datetime] = None
    ) -> Alarm:
        """Create and schedule a new alarm."""
        trigger_time = parse_alarm_time(time_str, now=now)
        clean_label = label.strip() or "Alarm"
        with self._lock:
            alarm = Alarm(
                id=self._next_id,
                trigger_time=trigger_time,
                label=clean_label,
            )
            self._alarms[alarm.id] = alarm
            self._next_id += 1
            return alarm

    def list_alarms(self) -> list[Alarm]:
        """Return a snapshot of all alarms ordered by ID."""
        with self._lock:
            return [
                Alarm(a.id, a.trigger_time, a.label, a.status)
                for a in sorted(self._alarms.values(), key=lambda x: x.id)
            ]

    def cancel_alarm(self, alarm_id: int) -> Alarm:
        """Cancel a PENDING or RINGING alarm."""
        with self._lock:
            alarm = self._get_alarm_or_raise(alarm_id)
            if alarm.status not in (AlarmStatus.PENDING, AlarmStatus.RINGING):
                raise ValueError(
                    f"Alarm {alarm_id} cannot be cancelled (status: {alarm.status.value})."
                )
            alarm.status = AlarmStatus.CANCELLED
            return alarm

    def stop_alarm(self, alarm_id: int) -> Alarm:
        """Dismiss a RINGING alarm."""
        with self._lock:
            alarm = self._get_alarm_or_raise(alarm_id)
            if alarm.status != AlarmStatus.RINGING:
                raise ValueError(
                    f"Alarm {alarm_id} is not ringing (status: {alarm.status.value})."
                )
            alarm.status = AlarmStatus.COMPLETED
            return alarm

    def snooze_alarm(
        self, alarm_id: int, minutes: int = 5, now: Optional[datetime] = None
    ) -> Alarm:
        """Snooze a RINGING alarm by a positive number of minutes."""
        if minutes <= 0:
            raise ValueError("Snooze duration must be a positive integer.")
        current = now or datetime.now()
        with self._lock:
            alarm = self._get_alarm_or_raise(alarm_id)
            if alarm.status != AlarmStatus.RINGING:
                raise ValueError(
                    f"Alarm {alarm_id} is not ringing (status: {alarm.status.value})."
                )
            alarm.trigger_time = current + timedelta(minutes=minutes)
            alarm.status = AlarmStatus.PENDING
            return alarm

    def check_due_alarms(self, now: Optional[datetime] = None) -> list[Alarm]:
        """Transition due PENDING alarms to RINGING and return them."""
        current = now or datetime.now()
        triggered: list[Alarm] = []
        with self._lock:
            for alarm in sorted(self._alarms.values(), key=lambda x: x.id):
                if alarm.status == AlarmStatus.PENDING and alarm.trigger_time <= current:
                    alarm.status = AlarmStatus.RINGING
                    triggered.append(alarm)
        return triggered

    def _get_alarm_or_raise(self, alarm_id: int) -> Alarm:
        alarm = self._alarms.get(alarm_id)
        if alarm is None:
            raise KeyError(f"Alarm {alarm_id} not found.")
        return alarm


class AlarmScheduler:
    """Background scheduler that polls AlarmManager without busy-waiting."""

    def __init__(
        self,
        manager: AlarmManager,
        on_trigger: Callable[[Alarm], None],
        poll_interval: float = 1.0,
    ) -> None:
        self._manager = manager
        self._on_trigger = on_trigger
        self._poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Start the background scheduler thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Signal the scheduler thread to stop and wait for it to exit."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self) -> None:
        while not self._stop_event.is_set():
            for alarm in self._manager.check_due_alarms():
                self._on_trigger(alarm)
            self._stop_event.wait(timeout=self._poll_interval)


def default_alert_handler(alarm: Alarm) -> None:
    """Emit a terminal bell (with visual banner fallback) for a ringing alarm."""
    time_str = alarm.trigger_time.strftime("%Y-%m-%d %H:%M")
    print(
        f"\n\a*** ALARM #{alarm.id} RINGING [{time_str}]: {alarm.label} ***\n"
        f"Use 'stop {alarm.id}' to dismiss or 'snooze {alarm.id} [minutes]' to snooze.\n> ",
        end="",
        flush=True,
    )


class AlarmCLI:
    """Interactive command-line interface for the alarm clock."""

    HELP_TEXT = (
        "Available commands:\n"
        "  add <HH:MM> [label]     Schedule a new alarm (24-hour format)\n"
        "  list                    Show all alarms\n"
        "  cancel <id>             Cancel a pending or ringing alarm\n"
        "  stop <id>               Dismiss a ringing alarm\n"
        "  snooze <id> [minutes]   Snooze a ringing alarm (default: 5 min)\n"
        "  help                    Show this help message\n"
        "  quit / exit             Exit the application"
    )

    def __init__(self, manager: AlarmManager) -> None:
        self._manager = manager

    def execute_command(self, raw_input: str) -> tuple[str, bool]:
        """Process a single command line. Returns (output_message, should_continue)."""
        stripped = raw_input.strip()
        if not stripped:
            return "", True

        parts = stripped.split(maxsplit=2)
        cmd = parts[0].lower()

        if cmd in ("quit", "exit"):
            return "Goodbye!", False
        if cmd == "help":
            return self.HELP_TEXT, True
        if cmd == "list":
            return self._handle_list(), True
        if cmd == "add":
            return self._handle_add(parts), True
        if cmd == "cancel":
            return self._handle_id_command(parts, self._manager.cancel_alarm, "Cancelled"), True
        if cmd == "stop":
            return self._handle_id_command(parts, self._manager.stop_alarm, "Stopped"), True
        if cmd == "snooze":
            return self._handle_snooze(parts), True

        return f"Unknown command: '{cmd}'. Type 'help' for available commands.", True

    def _handle_add(self, parts: list[str]) -> str:
        if len(parts) < 2:
            return "Usage: add <HH:MM> [label]"
        time_str = parts[1]
        label = parts[2] if len(parts) > 2 else ""
        try:
            alarm = self._manager.add_alarm(time_str, label)
            return (
                f"Alarm #{alarm.id} set for "
                f"{alarm.trigger_time.strftime('%Y-%m-%d %H:%M')} ({alarm.label})."
            )
        except ValueError as exc:
            return f"Error: {exc}"

    def _handle_list(self) -> str:
        alarms = self._manager.list_alarms()
        if not alarms:
            return "No alarms scheduled."
        lines = ["ID  | Trigger Time     | Status    | Label", "-" * 50]
        for a in alarms:
            lines.append(
                f"{a.id:<3} | {a.trigger_time.strftime('%Y-%m-%d %H:%M')} | "
                f"{a.status.value:<9} | {a.label}"
            )
        return "\n".join(lines)

    def _handle_id_command(
        self, parts: list[str], action: Callable[[int], Alarm], past_tense: str
    ) -> str:
        if len(parts) != 2:
            return f"Usage: {parts[0].lower()} <id>"
        try:
            alarm_id = int(parts[1])
            alarm = action(alarm_id)
            return f"{past_tense} alarm #{alarm.id} ({alarm.label})."
        except (ValueError, KeyError) as exc:
            return f"Error: {exc}"

    def _handle_snooze(self, parts: list[str]) -> str:
        if len(parts) < 2 or len(parts) > 3:
            return "Usage: snooze <id> [minutes]"
        try:
            alarm_id = int(parts[1])
            minutes = int(parts[2]) if len(parts) == 3 else 5
            alarm = self._manager.snooze_alarm(alarm_id, minutes=minutes)
            return (
                f"Snoozed alarm #{alarm.id} for {minutes} min "
                f"(next: {alarm.trigger_time.strftime('%Y-%m-%d %H:%M')})."
            )
        except (ValueError, KeyError) as exc:
            return f"Error: {exc}"

    def run(self) -> None:
        """Run the interactive REPL until the user exits."""
        print("Python CLI Alarm Clock. Type 'help' for commands.")
        while True:
            try:
                line = input("> ")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting...")
                break
            output, should_continue = self.execute_command(line)
            if output:
                print(output)
            if not should_continue:
                break


def main() -> int:
    """Application entry point."""
    manager = AlarmManager()
    scheduler = AlarmScheduler(manager, on_trigger=default_alert_handler)
    cli = AlarmCLI(manager)

    scheduler.start()
    try:
        cli.run()
    finally:
        scheduler.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
