# Log Monitoring

Checks today's CLI job logs for jobs that have run too long without
finishing, and reports the PIDs that would be terminated — **dry-run by
default**. Nothing is killed unless you explicitly pass `--apply`.

This is a rewrite of an old VBScript (`log_monitoring.vbs`, kept for
reference) that looped forever over a hard-coded directory and killed
processes with no dry-run. The Python version has no hard-coded paths,
runs once and exits by default, and validates every log before any
termination is attempted.

## How a job becomes a candidate

A log is checked when its name contains `CLI` before the timestamp —
`job.CLI.YYYY-MM-DD.HH.MM.SS.log`, or plain `cli.YYYY-MM-DD.HH.MM.SS.log`
— and it is dated today. Its job is a termination candidate when:

- the filename timestamp is older than the timeout (default 20 minutes), and
- the log contains neither `Complete Success` nor `Complete Failure`.

The PID is read from the log's `Process id: [n]` line (the brackets
are optional: `Process id: n` is also accepted). Logs from other
days and non-CLI files are ignored. Results are printed, never written
into the monitored directory.

## Requirements

- Python 3.10+ (standard library only — see `requirements.txt`)
- Windows with `taskkill.exe` for a real `--apply`. Dry-run works anywhere.

## Usage

Demo against the synthetic samples in `examples/` (one overdue, one
completed, one too young). `--now` pins the clock so the samples behave
the same whenever you run them:

```bat
python log_monitoring.py --now "2026-01-15 10:00:00"
```

```text
Dry-run: checking 3 log(s) in examples (timeout 20 min, now 2026-01-15 10:00:00):
  cli.2026-01-15.09.05.00.log  PID 4243  age 55 min  completed
  cli.2026-01-15.09.50.00.log  PID 4244  age 10 min  not overdue
  job.CLI.2026-01-15.09.00.00.log  PID 4242  age 60 min  overdue, unfinished
  Would terminate PID 4242 (dry-run, nothing killed).
Re-run with --apply to terminate.
```

Real use — point it at a log directory (still dry-run):

```bat
python log_monitoring.py --log-dir C:\path\to\logs
```

Options (all have safe defaults): `--timeout-minutes` (20),
`--window-start` / `--window-end` (operating window, 08:00–20:00;
outside it nothing is checked), `--interval-minutes` (10, watch mode
only), `--watch` (keep checking every interval until Ctrl+C; default is
run once and exit), `--now` (override the clock, for demo/testing).

## Risks of `--apply`

- It really force-terminates processes (`taskkill /PID <n> /F`). Unsaved
  work in those processes is lost.
- A PID is only as trustworthy as the log that named it. PIDs are reused
  by the OS: a stale log could name a PID that now belongs to an
  unrelated process. Only run `--apply` against a directory whose logs
  you trust, and review the dry-run output first, every time.
- Termination is attempted for every candidate; failures are reported
  and the exit code is 1, but candidates already terminated stay
  terminated.

## Exit codes

| Code | Meaning |
| ---- | ------- |
| 0 | Dry-run OK, all candidates terminated, outside window, or nothing overdue |
| 1 | A termination failed, or `--apply` on a non-Windows platform |
| 2 | Invalid input: missing/non-directory log path, malformed log filename or content, bad option values |

## Limitations

- Real termination uses Windows `taskkill` and is **not tested** here —
  the development machine is not Windows. The apply path is covered by
  tests with an injected fake killer; the real `taskkill` call itself is
  unverified.
- Age comes from the filename timestamp, not file modification time, so
  a job that is still writing its log can still look overdue. That
  matches the original script's behaviour.
- Only today's logs are checked; a job started before midnight is not
  seen the next day.
- The samples in `examples/` are synthetic and contain no real paths,
  accounts, or personal data.

## Tests

```bat
python -m unittest discover -s tests -v
```

Tests cover dry-run listing the candidate PID, bracketed and bare
`Process id:` lines, prefixed filenames (`job.CLI.…log`), completed and
not-yet-overdue jobs being left alone, missing directory, malformed
logs, the operating window, watch mode, and the apply path via an
injected fake killer. They never invoke real `taskkill` and never pass
the apply flag on the command line.
