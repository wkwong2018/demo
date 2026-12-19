"""Tests for task_scheduler_auto_importer.

The real schtasks.exe is never invoked: apply-path tests inject a fake
runner that only records the command it was given.
"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import task_scheduler_auto_importer as importer  # noqa: E402

VALID_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Author>Example</Author></RegistrationInfo>
  <Actions Context="Author">
    <Exec><Command>cmd.exe</Command><Arguments>/c echo hi</Arguments></Exec>
  </Actions>
</Task>
"""


class ImporterTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.xml_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_xml(self, name, content=VALID_XML):
        path = self.xml_dir / name
        path.write_text(content, encoding="utf-8")
        return path

    def run_main(self, argv, runner=None):
        out, err = io.StringIO(), io.StringIO()
        kwargs = {"runner": runner} if runner is not None else {}
        with redirect_stdout(out), redirect_stderr(err):
            code = importer.main(argv, **kwargs)
        return code, out.getvalue(), err.getvalue()


class DryRunTests(ImporterTestCase):
    def test_dry_run_success_lists_plan_and_changes_nothing(self):
        self.write_xml("alpha.xml")
        self.write_xml("beta.xml")
        runner = mock.Mock(side_effect=AssertionError("schtasks must not run"))
        code, out, _ = self.run_main(
            [str(self.xml_dir), "--task-folder", r"\ImportedTasks"], runner=runner)
        self.assertEqual(code, 0)
        self.assertIn(r"\ImportedTasks\alpha", out)
        self.assertIn(r"\ImportedTasks\beta", out)
        self.assertIn("Nothing was changed", out)
        runner.assert_not_called()

    def test_no_xml_files_is_an_error(self):
        code, _, err = self.run_main([str(self.xml_dir)])
        self.assertEqual(code, 2)
        self.assertIn("no .xml files", err)

    def test_missing_directory_is_an_error(self):
        code, _, err = self.run_main([str(self.xml_dir / "does-not-exist")])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_malformed_xml_is_an_error(self):
        self.write_xml("broken.xml", "<Task><unclosed>")
        code, _, err = self.run_main([str(self.xml_dir)])
        self.assertEqual(code, 2)
        self.assertIn("malformed XML", err)

    def test_non_task_root_is_an_error(self):
        self.write_xml("other.xml", "<NotATask />")
        code, _, err = self.run_main([str(self.xml_dir)])
        self.assertEqual(code, 2)
        self.assertIn("expected <Task>", err)

    def test_invalid_task_folder_is_an_error(self):
        self.write_xml("alpha.xml")
        for folder in ("", "\\", r"\Bad|Folder", r"\..\Escape"):
            with self.subTest(folder=folder):
                code, _, _ = self.run_main(
                    [str(self.xml_dir), "--task-folder", folder])
                self.assertEqual(code, 2)


class ApplyTests(ImporterTestCase):
    def fake_runner(self, returncode=0):
        calls = []

        def runner(command, capture_output, text):
            calls.append(command)
            return SimpleNamespace(returncode=returncode,
                                   stdout="", stderr="simulated failure")
        return runner, calls

    def test_apply_builds_schtasks_command_without_printing_password(self):
        self.write_xml("alpha.xml")
        runner, calls = self.fake_runner()
        with mock.patch.dict(os.environ, {"EXAMPLE_TASK_PW": "not-a-real-password"}):
            code, out, err = self.run_main(
                [str(self.xml_dir), "--apply",
                 "--account", r"EXAMPLE\svc-tasks",
                 "--password-env", "EXAMPLE_TASK_PW"],
                runner=runner)
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        command = calls[0]
        self.assertEqual(command[:4],
                         ["schtasks.exe", "/Create", "/TN", r"\ImportedTasks\alpha"])
        self.assertIn("/XML", command)
        self.assertNotIn("not-a-real-password", out + err)

    def test_apply_failure_returns_exit_1(self):
        self.write_xml("alpha.xml")
        runner, _ = self.fake_runner(returncode=1)
        code, _, err = self.run_main([str(self.xml_dir), "--apply"], runner=runner)
        self.assertEqual(code, 1)
        self.assertIn("FAILED", err)

    def test_password_env_without_account_is_an_error(self):
        self.write_xml("alpha.xml")
        runner, calls = self.fake_runner()
        code, _, err = self.run_main(
            [str(self.xml_dir), "--apply", "--password-env", "EXAMPLE_TASK_PW"],
            runner=runner)
        self.assertEqual(code, 2)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
