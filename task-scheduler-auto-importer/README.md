# Task Scheduler Auto Importer

Imports a folder of Windows Task Scheduler XML definitions into a target
Task Scheduler folder — **dry-run by default**. Nothing on the machine is
changed unless you explicitly pass `--apply`.

This is a rewrite of an old batch script that hard-coded an account,
read a password from a plain-text `.ini` file, imported immediately, and
ended with `pause`. None of that remains: no credentials in code, no
password files, no implicit import, clear exit codes.

## Requirements

- Python 3.10+ (standard library only — see `requirements.txt`)
- Windows with `schtasks.exe` for a real `--apply` import.
  Dry-run validation works on any platform.

## Usage

Dry-run (default — validates the XML and prints the plan, changes nothing):

```bat
python task_scheduler_auto_importer.py examples --task-folder "\ImportedTasks"
```

```text
Dry-run: 1 task(s) would be imported into \ImportedTasks:
  examples\sample-task.xml  ->  \ImportedTasks\sample-task
Nothing was changed. Re-run with --apply to import.
```

Real import (Windows only):

```bat
python task_scheduler_auto_importer.py C:\path\to\xml --task-folder "\ImportedTasks" --apply
```

The task name is taken from the XML file name (`sample-task.xml` becomes
`\ImportedTasks\sample-task`). `--recursive` also scans subdirectories;
duplicate task names are rejected. `task-scheduler-auto-importer.bat` is a
thin wrapper that forwards arguments to the Python tool.

### Running tasks as a specific account

Pass the account on the command line and name an environment variable
that holds its password. The password is read from the environment at
import time, passed to `schtasks.exe`, and never printed or stored:

```bat
set TASK_ACCOUNT_PW=<set this outside the repo, never commit it>
python task_scheduler_auto_importer.py C:\path\to\xml --apply ^
    --account "DOMAIN\svc-tasks" --password-env TASK_ACCOUNT_PW
```

## Exit codes

| Code | Meaning |
| ---- | ------- |
| 0 | Dry-run plan OK, or all tasks imported |
| 1 | `schtasks.exe` failed while importing |
| 2 | Invalid input: missing/empty XML directory, malformed XML, non-`<Task>` root, invalid task folder, duplicate task names, or bad account options |

## Risks of `--apply`

- It really creates/overwrites scheduled tasks (`schtasks /Create /F`):
  an existing task with the same path is replaced.
- Imported XML can run arbitrary commands on a schedule. Only import
  XML you have reviewed, from a source you trust.
- Running tasks under a service account grants them that account's
  privileges. Prefer least-privilege accounts, and never commit a real
  password to this repo, a script, or a plain-text file.
- Review the dry-run plan first, every time.

## Limitations

- Validation is structural (well-formed XML, `<Task>` root); it does not
  fully validate against the Task Scheduler schema, so `schtasks.exe`
  may still reject a file at import time.
- Import stops at the first failure; tasks already imported stay imported.
- The sample in `examples/` is synthetic (echoes a line daily) and
  contains no real account, domain, or personal data.

## Tests

```bat
python -m unittest discover -s tests -v
```

Tests cover dry-run success, no XML, missing directory, malformed XML,
non-`<Task>` root, invalid task folder, and the apply path. They inject a
fake runner, so the real `schtasks.exe` is never invoked.
```
