#!/usr/bin/env python3
"""Flag overdue, unfinished CLI jobs from their logs — dry-run by default.

A candidate's log name contains CLI before the timestamp (job.CLI.…log
or cli.…log), is dated today, older than the timeout, and contains
neither "Complete Success" nor "Complete Failure". Nothing is terminated
unless --apply is passed (Windows taskkill). Replaces a VBScript that
looped forever over a hard-coded directory, killing with no dry-run.
"""
import argparse
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, time as day_time
from pathlib import Path

# Any prefix may precede CLI.
NAME_RE = re.compile(
    r"^.*cli\.(\d{4}-\d{2}-\d{2})\.(\d{2})\.(\d{2})\.(\d{2})\.log$", re.I)
LOOSE_RE = re.compile(r"^.*cli\..*\.log$", re.I)
# Old logs bracket the PID, "Process id: [n]"; bare "Process id: n" too.
PID_RE = re.compile(r"Process id:\s*(?:\[(\d+)\]|(\d+))")
COMPLETE_MARKERS = ("Complete Success", "Complete Failure")


class InputError(Exception):
    """Invalid input or malformed log; exit code 2."""


@dataclass
class Config:
    log_dir: Path = Path("examples")
    timeout_minutes: float = 20
    window_start: day_time = day_time(8, 0)
    window_end: day_time = day_time(20, 0)
    interval_minutes: float = 10
    apply: bool = False
    watch: bool = False
    now: datetime | None = None


@dataclass
class LogEntry:
    path: Path
    pid: int
    completed: bool
    age_minutes: float
    overdue: bool  # unfinished and older than the timeout

    @property
    def status(self):
        if self.completed:
            return "completed"
        return "overdue, unfinished" if self.overdue else "not overdue"


def parse_log(path, now, timeout_minutes):
    match = NAME_RE.match(path.name)
    if not match:
        raise InputError("malformed log filename (want "
                         f"[prefix.]cli.YYYY-MM-DD.HH.MM.SS.log): {path.name}")
    try:
        started = datetime.strptime(
            f"{match.group(1)} {match.group(2)}:{match.group(3)}:{match.group(4)}",
            "%Y-%m-%d %H:%M:%S")
        text = path.read_text(encoding="utf-8", errors="replace")
    except (ValueError, OSError) as exc:
        raise InputError(f"cannot parse log {path.name}: {exc}") from exc
    pid = PID_RE.search(text)
    if not pid:
        raise InputError(f"malformed log, no 'Process id: [n]' line: {path.name}")
    age = (now - started).total_seconds() / 60
    completed = any(m in text for m in COMPLETE_MARKERS)
    return LogEntry(path, int(pid.group(1) or pid.group(2)), completed, age,
                    overdue=not completed and age > timeout_minutes)


def scan(cfg, now):
    """Parse today's logs before any termination."""
    if not cfg.log_dir.exists():
        raise InputError(f"log directory does not exist: {cfg.log_dir}")
    if not cfg.log_dir.is_dir():
        raise InputError(f"log path is not a directory: {cfg.log_dir}")
    entries = []
    for path in sorted(cfg.log_dir.iterdir()):
        if not path.is_file() or not LOOSE_RE.match(path.name):
            continue
        match = NAME_RE.match(path.name)
        if match and match.group(1) != now.strftime("%Y-%m-%d"):
            continue  # only today's logs are checked
        entries.append(parse_log(path, now, cfg.timeout_minutes))
    return entries


def taskkill(pid):
    """Terminate one PID on Windows; never called in tests/dry-run."""
    r = subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise OSError(f"taskkill failed for PID {pid}: "
                      f"{(r.stdout + r.stderr).strip()}")


def run_once(cfg, killer=None, stream=None):
    stream = stream if stream is not None else sys.stdout
    now = cfg.now or datetime.now()
    if not cfg.window_start <= now.time() <= cfg.window_end:
        print(f"Outside operating window ({cfg.window_start:%H:%M}-"
              f"{cfg.window_end:%H:%M}); nothing checked.", file=stream)
        return 0
    try:
        entries = scan(cfg, now)
    except InputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"{'Apply' if cfg.apply else 'Dry-run'}: checking {len(entries)} "
          f"log(s) in {cfg.log_dir} (timeout {cfg.timeout_minutes:g} min, "
          f"now {now:%Y-%m-%d %H:%M:%S}):", file=stream)
    for e in entries:
        print(f"  {e.path.name}  PID {e.pid}  age {e.age_minutes:.0f} min  "
              f"{e.status}", file=stream)
    candidates = list(dict.fromkeys(e.pid for e in entries if e.overdue))
    if not candidates:
        print("No overdue, unfinished jobs. Nothing to terminate.", file=stream)
        return 0
    if not cfg.apply:
        for pid in candidates:
            print(f"  Would terminate PID {pid} (dry-run, nothing killed).",
                  file=stream)
        print("Re-run with --apply to terminate.", file=stream)
        return 0
    if killer is None:
        if sys.platform != "win32":
            print("Error: --apply needs Windows taskkill; not supported "
                  "on this platform.", file=sys.stderr)
            return 1
        killer = taskkill
    failures = 0
    for pid in candidates:
        try:
            killer(pid)
            print(f"  Terminated PID {pid}.", file=stream)
        except Exception as exc:  # keep going; report every failure
            failures += 1
            print(f"Error: could not terminate PID {pid}: {exc}", file=sys.stderr)
    return 1 if failures else 0


def run_watch(cfg, killer=None, stream=None, sleep=time.sleep):
    """Repeat run_once; only entered with --watch."""
    while True:
        code = run_once(cfg, killer, stream)
        if code != 0:
            return code
        sleep(cfg.interval_minutes * 60)


def _parsed(fmt):
    def parse(value):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"want {fmt}, got {value!r}") from None
    return parse


def main(argv=None, killer=None, stream=None, sleep=time.sleep):
    p = argparse.ArgumentParser(
        description="Flag overdue CLI jobs. Dry-run unless --apply.")
    p.add_argument("--log-dir", type=Path, default=Path("examples"))
    p.add_argument("--timeout-minutes", type=float, default=20)
    p.add_argument("--window-start", type=lambda v: _parsed("%H:%M")(v).time(),
                   default=day_time(8, 0))
    p.add_argument("--window-end", type=lambda v: _parsed("%H:%M")(v).time(),
                   default=day_time(20, 0))
    p.add_argument("--interval-minutes", type=float, default=10)
    p.add_argument("--watch", action="store_true",
                   help="keep checking until Ctrl+C (default: run once)")
    p.add_argument("--apply", action="store_true",
                   help="actually terminate candidate PIDs (Windows)")
    p.add_argument("--now", type=_parsed("%Y-%m-%d %H:%M:%S"),
                   help="override now (demo/tests)")
    a = p.parse_args(argv)
    if a.timeout_minutes <= 0 or a.interval_minutes <= 0:
        print("Error: timeout and interval must be > 0.", file=sys.stderr)
        return 2
    if a.window_start >= a.window_end:
        print("Error: --window-start must be before --window-end.", file=sys.stderr)
        return 2
    cfg = Config(a.log_dir, a.timeout_minutes, a.window_start, a.window_end,
                 a.interval_minutes, a.apply, a.watch, a.now)
    try:
        return (run_watch(cfg, killer, stream, sleep) if cfg.watch
                else run_once(cfg, killer, stream))
    except KeyboardInterrupt:
        print("Stopped.", file=stream if stream is not None else sys.stdout)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
