import io
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import log_monitoring as lm

NOW = datetime(2026, 1, 15, 10, 0, 0)


class LogMonitoringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.killed = []

    def tearDown(self):
        self.tmp.cleanup()

    def write_log(self, name, pid=4242, extra="Still working...",
                  bracketed=True):
        # Old logs write "Process id: [n]"; that is the default here.
        pid_text = f"[{pid}]" if bracketed else str(pid)
        (self.dir / name).write_text(
            f"Process id: {pid_text}\nJob started.\n{extra}\n",
            encoding="utf-8")

    def cfg(self, **kw):
        return lm.Config(log_dir=self.dir, now=NOW, **kw)

    def run_cfg(self, cfg):
        out = io.StringIO()
        code = lm.run_once(cfg, killer=self.killed.append, stream=out)
        return code, out.getvalue()

    def test_dry_run_lists_candidate_and_kills_nothing(self):
        self.write_log("cli.2026-01-15.09.00.00.log", pid=4242)
        out = io.StringIO()
        code = lm.main(["--log-dir", str(self.dir),
                        "--now", "2026-01-15 10:00:00"],
                       killer=self.killed.append, stream=out)
        self.assertEqual(code, 0)
        self.assertIn("Would terminate PID 4242", out.getvalue())
        self.assertEqual(self.killed, [])

    def test_bracketed_pid_and_prefixed_filename(self):
        # CEO QC case: job.CLI.…log containing "Process id: [4242]".
        self.write_log("job.CLI.2026-01-15.09.00.00.log", pid=4242)
        code, out = self.run_cfg(self.cfg())
        self.assertEqual(code, 0)
        self.assertIn("checking 1 log(s)", out)
        self.assertIn("Would terminate PID 4242", out)
        self.assertEqual(self.killed, [])

    def test_bare_pid_still_accepted(self):
        self.write_log("cli.2026-01-15.09.00.00.log", pid=4242,
                       bracketed=False)
        code, out = self.run_cfg(self.cfg())
        self.assertEqual(code, 0)
        self.assertIn("Would terminate PID 4242", out)
        self.assertEqual(self.killed, [])

    def test_completed_jobs_are_left_alone(self):
        for marker in ("Complete Success", "Complete Failure"):
            with self.subTest(marker=marker):
                self.write_log("cli.2026-01-15.09.00.00.log", extra=marker)
                code, out = self.run_cfg(self.cfg(apply=True))
                self.assertEqual(code, 0)
                self.assertIn("completed", out)
                self.assertEqual(self.killed, [])

    def test_not_yet_overdue_is_left_alone(self):
        self.write_log("cli.2026-01-15.09.50.00.log")   # 10 min old
        self.write_log("cli.2026-01-15.09.40.00.log", pid=4243)  # exactly 20
        code, out = self.run_cfg(self.cfg(apply=True))
        self.assertEqual(code, 0)
        self.assertIn("Nothing to terminate", out)
        self.assertEqual(self.killed, [])

    def test_missing_directory_is_error_2(self):
        code = lm.main(["--log-dir", str(self.dir / "nope"),
                        "--now", "2026-01-15 10:00:00"],
                       killer=self.killed.append, stream=io.StringIO())
        self.assertEqual(code, 2)
        self.assertEqual(self.killed, [])

    def test_log_path_not_a_directory_is_error_2(self):
        a_file = self.dir / "a-file"
        a_file.write_text("x", encoding="utf-8")
        code, _ = self.run_cfg(lm.Config(log_dir=a_file, now=NOW))
        self.assertEqual(code, 2)

    def test_malformed_log_aborts_before_any_kill(self):
        self.write_log("cli.2026-01-15.09.00.00.log", pid=4242)  # candidate
        (self.dir / "cli.2026-01-15.09.01.00.log").write_text(
            "no pid line here\n", encoding="utf-8")
        code, _ = self.run_cfg(self.cfg(apply=True))
        self.assertEqual(code, 2)
        self.assertEqual(self.killed, [])  # validated all before killing

    def test_malformed_filename_is_error_2(self):
        self.write_log("job.CLI.not-a-timestamp.log")
        code, _ = self.run_cfg(self.cfg())
        self.assertEqual(code, 2)
        self.assertEqual(self.killed, [])

    def test_apply_terminates_only_candidates_once_each(self):
        self.write_log("cli.2026-01-15.09.00.00.log", pid=4242)
        self.write_log("cli.2026-01-15.09.02.00.log", pid=4242)  # same PID
        self.write_log("cli.2026-01-15.09.05.00.log", pid=4243,
                       extra="Complete Success")
        self.write_log("cli.2026-01-15.09.50.00.log", pid=4244)
        code, out = self.run_cfg(self.cfg(apply=True))
        self.assertEqual(code, 0)
        self.assertEqual(self.killed, [4242])
        self.assertIn("Terminated PID 4242", out)

    def test_killer_failure_is_error_1(self):
        self.write_log("cli.2026-01-15.09.00.00.log")

        def bad_killer(pid):
            raise OSError("boom")

        code = lm.run_once(self.cfg(apply=True), killer=bad_killer,
                           stream=io.StringIO())
        self.assertEqual(code, 1)

    def test_outside_window_checks_nothing(self):
        self.write_log("cli.2026-01-15.06.00.00.log")
        cfg = lm.Config(log_dir=self.dir, apply=True,
                        now=datetime(2026, 1, 15, 7, 0, 0))
        code, out = self.run_cfg(cfg)
        self.assertEqual(code, 0)
        self.assertIn("Outside operating window", out)
        self.assertEqual(self.killed, [])

    def test_other_days_and_non_cli_files_ignored(self):
        self.write_log("job.CLI.2026-01-14.09.00.00.log")  # yesterday
        (self.dir / "monitoring_alerts.log").write_text(
            "Process id: 9999\n", encoding="utf-8")
        code, out = self.run_cfg(self.cfg(apply=True))
        self.assertEqual(code, 0)
        self.assertIn("checking 0 log(s)", out)
        self.assertEqual(self.killed, [])

    def test_watch_repeats_until_interrupted(self):
        self.write_log("cli.2026-01-15.09.50.00.log")
        sleeps = []

        def fake_sleep(seconds):
            sleeps.append(seconds)
            if len(sleeps) == 2:
                raise KeyboardInterrupt

        out = io.StringIO()
        code = lm.main(["--log-dir", str(self.dir), "--watch",
                        "--now", "2026-01-15 10:00:00"],
                       killer=self.killed.append, stream=out, sleep=fake_sleep)
        self.assertEqual(code, 0)
        self.assertEqual(sleeps, [600, 600])  # default 10-minute interval
        self.assertEqual(out.getvalue().count("Dry-run:"), 2)
        self.assertEqual(self.killed, [])

    def test_invalid_timeout_is_error_2(self):
        code = lm.main(["--log-dir", str(self.dir), "--timeout-minutes", "0",
                        "--now", "2026-01-15 10:00:00"],
                       killer=self.killed.append, stream=io.StringIO())
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
