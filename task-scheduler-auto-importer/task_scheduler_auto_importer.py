#!/usr/bin/env python3
"""Import Windows Task Scheduler XML definitions, safely.

Dry-run is the default: the tool validates every XML file and prints the
import plan without touching Task Scheduler. A real import only happens
with the explicit ``--apply`` switch (Windows only, via ``schtasks.exe``).

No password is ever read from a file, hard-coded, or printed. If a task
must run as a specific account, pass ``--account`` and name an environment
variable holding the password with ``--password-env``; the value is read
from the environment at apply time and passed straight to ``schtasks``.

Exit codes: 0 = success, 1 = an import failed, 2 = invalid input.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

EXIT_OK = 0
EXIT_IMPORT_FAILED = 1
EXIT_INVALID_INPUT = 2

_INVALID_FOLDER_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


class InputError(Exception):
    """Raised for any invalid input; maps to exit code 2."""


@dataclass(frozen=True)
class PlannedTask:
    xml_path: Path
    task_name: str  # file stem, e.g. "sample-task"
    task_path: str  # full Task Scheduler path, e.g. r"\ImportedTasks\sample-task"


def validate_task_folder(folder: str) -> str:
    """Normalise and validate a Task Scheduler folder path.

    Accepts ``ImportedTasks`` or ``\\ImportedTasks\\Sub`` and returns the
    canonical form with a single leading backslash and no trailing one.
    """
    cleaned = folder.strip().strip("\\")
    if not cleaned:
        raise InputError("task folder must not be empty or the root folder")
    if _INVALID_FOLDER_CHARS.search(cleaned):
        raise InputError(f"task folder contains invalid characters: {folder!r}")
    parts = cleaned.split("\\")
    if any(part.strip() in ("", ".", "..") for part in parts):
        raise InputError(f"task folder has an empty or relative segment: {folder!r}")
    return "\\" + "\\".join(part.strip() for part in parts)


def discover_xml_files(xml_dir: Path, recursive: bool = False) -> list[Path]:
    if not xml_dir.exists():
        raise InputError(f"XML directory does not exist: {xml_dir}")
    if not xml_dir.is_dir():
        raise InputError(f"XML path is not a directory: {xml_dir}")
    pattern = "**/*.xml" if recursive else "*.xml"
    files = sorted(p for p in xml_dir.glob(pattern) if p.is_file())
    if not files:
        raise InputError(f"no .xml files found in {xml_dir}")
    return files


def validate_task_xml(xml_path: Path) -> None:
    """Check the file is well-formed XML with a <Task> root element."""
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        raise InputError(f"{xml_path.name}: malformed XML ({exc})") from exc
    except OSError as exc:
        raise InputError(f"{xml_path.name}: cannot read file ({exc})") from exc
    local_name = root.tag.rsplit("}", 1)[-1]  # strip any XML namespace
    if local_name != "Task":
        raise InputError(
            f"{xml_path.name}: root element is <{local_name}>, expected <Task>"
        )


def build_plan(xml_dir: Path, task_folder: str, recursive: bool = False) -> list[PlannedTask]:
    """Validate inputs and return the import plan. Never imports anything."""
    folder = validate_task_folder(task_folder)
    plan: list[PlannedTask] = []
    seen: dict[str, Path] = {}
    for xml_path in discover_xml_files(xml_dir, recursive=recursive):
        validate_task_xml(xml_path)
        name = xml_path.stem
        key = name.casefold()
        if key in seen:
            raise InputError(
                f"duplicate task name {name!r}: {seen[key]} and {xml_path}"
            )
        seen[key] = xml_path
        plan.append(PlannedTask(xml_path, name, f"{folder}\\{name}"))
    return plan


def apply_plan(
    plan: list[PlannedTask],
    account: str | None = None,
    password_env: str | None = None,
    runner=subprocess.run,
) -> int:
    """Run schtasks for each planned task. Returns an exit code.

    ``runner`` is injectable so tests never invoke the real schtasks.
    The password (if any) is read from the named environment variable,
    passed as an argument, and never printed.
    """
    password = None
    if password_env:
        if not account:
            raise InputError("--password-env requires --account")
        password = os.environ.get(password_env)
        if not password:
            raise InputError(
                f"environment variable {password_env} is not set or is empty"
            )
    for task in plan:
        command = [
            "schtasks.exe", "/Create",
            "/TN", task.task_path,
            "/XML", str(task.xml_path),
            "/F",  # overwrite an existing task with the same path
        ]
        if account:
            command += ["/RU", account]
            if password:
                command += ["/RP", password]
        result = runner(command, capture_output=True, text=True)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            print(f"FAILED {task.task_path}: {detail}", file=sys.stderr)
            return EXIT_IMPORT_FAILED
        print(f"Imported {task.task_path} from {task.xml_path.name}")
    return EXIT_OK


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate and (only with --apply) import Task Scheduler XML files. "
                    "Default is a dry-run that changes nothing."
    )
    parser.add_argument("xml_dir", type=Path,
                        help="directory containing Task Scheduler .xml files")
    parser.add_argument("--task-folder", default=r"\ImportedTasks",
                        help=r"target Task Scheduler folder (default: \ImportedTasks)")
    parser.add_argument("--recursive", action="store_true",
                        help="also look for .xml files in subdirectories")
    parser.add_argument("--apply", action="store_true",
                        help="actually import via schtasks.exe (Windows only). "
                             "Without this switch the run is a dry-run.")
    parser.add_argument("--account",
                        help="account the imported tasks should run as (apply only)")
    parser.add_argument("--password-env", metavar="ENV_VAR",
                        help="name of an environment variable holding the account "
                             "password (apply only; the value is never printed)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, runner=subprocess.run) -> int:
    args = parse_args(argv)
    try:
        plan = build_plan(args.xml_dir, args.task_folder, recursive=args.recursive)
        if not args.apply:
            print(f"Dry-run: {len(plan)} task(s) would be imported "
                  f"into {validate_task_folder(args.task_folder)}:")
            for task in plan:
                print(f"  {task.xml_path}  ->  {task.task_path}")
            print("Nothing was changed. Re-run with --apply to import.")
            return EXIT_OK
        if args.password_env and not args.account:
            raise InputError("--password-env requires --account")
        return apply_plan(plan, account=args.account,
                          password_env=args.password_env, runner=runner)
    except InputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_INVALID_INPUT


if __name__ == "__main__":
    sys.exit(main())
