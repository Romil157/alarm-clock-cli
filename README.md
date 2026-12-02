# Python CLI Alarm Clock

A lightweight, thread-safe command-line alarm clock built with Python's standard library.

## Features

- Schedule multiple alarms using 24-hour `HH:MM` format with optional labels
- Automatic next-day rollover if the specified time has already passed today
- List all alarms with ID, trigger time, status (`PENDING`, `RINGING`, `COMPLETED`, `CANCELLED`), and label
- Cancel pending or ringing alarms
- Dismiss (`stop`) or `snooze` ringing alarms (default 5 minutes)
- Terminal bell (`\a`) alert with visual banner fallback
- Clean, non-busy-waiting background scheduler and graceful shutdown

## Requirements

- Python 3.13+ (uses only the Python standard library; no external dependencies)

## Setup & Run

```bash
python alarm_clock.py
```

## Available CLI Commands

```text
add <HH:MM> [label]     Schedule a new alarm (24-hour format)
list                    Show all alarms
cancel <id>             Cancel a pending or ringing alarm
stop <id>               Dismiss a ringing alarm
snooze <id> [minutes]   Snooze a ringing alarm (default: 5 min)
help                    Show help message
quit / exit             Exit the application
```

### Example Session

```text
> add 07:30 Morning Alarm
Alarm #1 set for 2026-12-03 07:30 (Morning Alarm).
> list
ID  | Trigger Time     | Status    | Label
--------------------------------------------------
1   | 2026-12-03 07:30 | PENDING   | Morning Alarm
> quit
Goodbye!
```

## Architecture & Key Design Decisions

- **Separation of Concerns**:
  - `Alarm` & `AlarmStatus`: Dataclass and Enum representing alarm state.
  - `AlarmManager`: Thread-safe (`threading.Lock`) in-memory store and state-transition logic.
  - `AlarmScheduler`: Daemon `threading.Thread` using `threading.Event.wait(timeout=1.0)` to avoid busy-waiting and enable immediate shutdown.
  - `AlarmCLI`: Interactive REPL decoupled from scheduling so commands can be unit-tested directly.
- **Testability**: Time-dependent methods accept an optional `now: datetime` parameter, allowing deterministic unit tests without `time.sleep()`.

## Testing

```bash
python -m unittest discover -s tests -v
```

## Known Limitations & Assumptions

- **In-memory only**: Alarms are not persisted across application restarts.
- **Minute-level scheduling**: Alarms are specified in `HH:MM` (seconds default to `00`).
- **Terminal audio**: Relies on ASCII bell (`\a`), which some terminals may mute; a visual banner is always printed.
- **Interactive input**: When an alarm rings while waiting at `input()`, the alert banner prints asynchronously to `stdout`.
