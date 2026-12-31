# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the real POSIX entry point with loopback-only HTTP and help output."""

import functools
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipIf(os.geteuid() == 0, "Use a normal user, just like install.sh")
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "checkout with spaces"
        shutil.copytree(ROOT / "payload", self.root / "payload")
        shutil.copyfile(ROOT / "install.sh", self.root / "install.sh")
        self.env = {"HOME": tmp.name, "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
        self.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(self.root)))
        self.port = str(self.server.server_port)
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def execute(self, *args):
        return subprocess.run(args, env=self.env, cwd=self.root.parent, check=False,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              start_new_session=True, timeout=30)

    def http(self):
        return self.execute("sh", "-c",
                            'curl -qfsSL --noproxy 127.0.0.1 "http://127.0.0.1:$1/install.sh" '
                            '| sh -s -- --local-http "$1" --help', "test", self.port)

    def local(self, *args):
        return self.execute("sh", str(self.root / "install.sh"), *args)

    def test_reviewed_pin_and_posix_syntax(self):
        syntax = self.execute("sh", "-n", str(self.root / "install.sh"))
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        checked = self.execute(sys.executable, "-B", str(ROOT / "tools/pin.py"), "--check")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertRegex(checked.stdout.strip(), r"^[0-9a-f]{40}$")

    def test_local_and_piped_loopback_download(self):
        for result in (self.local("--local", "--help"), self.http()):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("usage: Dollarbird", result.stdout)

    def test_modified_executable_is_not_run(self):
        marker = self.root.parent / "executed"
        (self.root / "payload/cli.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
        for result in (self.local("--local", "--help"), self.http()):
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SHA-256 mismatch for cli.py", result.stderr)
            self.assertFalse(marker.exists())

    def test_last_file_fails_before_any_payload_output(self):
        target = self.root / "payload/assets/watermark.png"
        target.write_bytes(target.read_bytes() + b"modified")
        for result in (self.local("--local", "--help"), self.http()):
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SHA-256 mismatch for assets/watermark.png", result.stderr)
            self.assertNotIn("usage: Dollarbird", result.stdout)

    def test_incomplete_download_and_untrusted_address_are_refused(self):
        (self.root / "payload/boot.py").unlink()
        result = self.http()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Cannot fetch boot.py", result.stderr)
        for value in ("", "0", "65536", "127.0.0.1:8000", "8000/../", "https://example.org"):
            result = self.local("--local-http", value, "--help")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("port", result.stderr)


if __name__ == "__main__":
    unittest.main()
