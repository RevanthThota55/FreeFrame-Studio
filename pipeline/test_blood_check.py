"""Offline checks for the optional Blood launcher. No compiler required."""

import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import blood_check


class BloodLauncherTests(unittest.TestCase):
    def test_help_without_compiler(self):
        with contextlib.redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as result:
            blood_check.main(["--help"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("--compiler", output.getvalue())

    def test_wrong_compiler_version_stops_before_export(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(subprocess, "check_output", return_value="blood 0.0.1"), \
                patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "Expected Blood"):
                blood_check.run_checks(Path(sys.executable), Path(folder), Path(folder))
            run.assert_not_called()

    def test_command_failure_is_visible_and_temporary_files_are_removed(self):
        with tempfile.TemporaryDirectory() as source:
            with patch.object(blood_check, "run_checks",
                              side_effect=subprocess.CalledProcessError(1, ["blood", "test"])) as run, \
                    contextlib.redirect_stderr(io.StringIO()) as errors, \
                    self.assertRaises(SystemExit) as result:
                blood_check.main(["--source", source, "--compiler", sys.executable])
            self.assertEqual(result.exception.code, 1)
            self.assertIn("Blood check failed", errors.getvalue())
            self.assertFalse(run.call_args.args[2].exists())
            self.assertTrue(Path(source).exists())
